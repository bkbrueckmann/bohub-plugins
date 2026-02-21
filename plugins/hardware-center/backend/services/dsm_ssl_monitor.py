"""DSM SSL Certificate Monitor."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any

from app.models.dsm import DsmAlertLevel, DsmCertificate
from app.services.settings_service import get_settings


def _dsm_settings() -> dict[str, Any]:
    return get_settings("dsm")


def _integration_mode() -> str:
    cfg = _dsm_settings()
    return cfg.get("integration", "mock")


def _mock_certificates() -> list[DsmCertificate]:
    """Generate mock certificate data for development."""
    now = datetime.utcnow()
    return [
        DsmCertificate(
            cert_id="abc123",
            domain="bohub.synology.me",
            issuer="Let's Encrypt",
            valid_from=now - timedelta(days=60),
            valid_until=now + timedelta(days=30),
            days_until_expiry=30,
            status=DsmAlertLevel.INFO,
            path="/usr/syno/etc/certificate/_archive/abc123/cert.pem",
            is_default=True,
        ),
        DsmCertificate(
            cert_id="def456",
            domain="*.synology.me",
            issuer="Synology Inc.",
            valid_from=now - timedelta(days=300),
            valid_until=now + timedelta(days=65),
            days_until_expiry=65,
            status=DsmAlertLevel.INFO,
            path="/usr/syno/etc/certificate/_archive/def456/cert.pem",
            is_default=False,
        ),
    ]


def _get_cert_thresholds() -> dict[str, int]:
    cfg = _dsm_settings()
    thresholds = cfg.get("thresholds", {}).get("certificate", {})
    return {
        "warning": thresholds.get("warning", 30),
        "critical": thresholds.get("critical", 7),
    }


def _evaluate_cert_status(days_until_expiry: int) -> DsmAlertLevel:
    thresholds = _get_cert_thresholds()
    if days_until_expiry <= thresholds["critical"]:
        return DsmAlertLevel.CRITICAL
    if days_until_expiry <= thresholds["warning"]:
        return DsmAlertLevel.WARNING
    return DsmAlertLevel.INFO


def list_certificates(dry_run: bool = False) -> list[DsmCertificate]:
    """List all SSL certificates from DSM."""
    if _integration_mode() == "mock":
        return _mock_certificates()

    results: list[DsmCertificate] = []

    try:
        from app.services.dsm_monitor import _execute_dsm_cmd
        # Read certificate INFO file (fallback to sudo if needed)
        stdout = ""
        for cmd in (
            "cat /usr/syno/etc/certificate/_archive/INFO",
            "sudo cat /usr/syno/etc/certificate/_archive/INFO",
        ):
            out, _ = _execute_dsm_cmd(cmd, dry_run)
            if out:
                stdout = out
                break
        if not stdout:
            return results

        try:
            cert_info = json.loads(stdout)
        except json.JSONDecodeError:
            return results

        now = datetime.utcnow()

        for cert_id, cert_data in cert_info.items():
            if not isinstance(cert_data, dict):
                continue

            services = cert_data.get("services", [])
            is_default = any(
                s.get("subscriber") == "system" and s.get("service") == "default"
                for s in services
                if isinstance(s, dict)
            )

            desc = cert_data.get("desc", cert_id) or cert_id

            # Try to get certificate dates via openssl
            cert_path = f"/usr/syno/etc/certificate/_archive/{cert_id}/cert.pem"
            valid_from = now
            valid_until = now
            issuer = "Unknown"
            dates_parsed = False

            try:
                from app.services.dsm_monitor import _execute_dsm_cmd
                date_stdout = ""
                for date_cmd in (
                    f"openssl x509 -in {cert_path} -noout -dates -subject -issuer",
                    f"sudo openssl x509 -in {cert_path} -noout -dates -subject -issuer",
                ):
                    out, _ = _execute_dsm_cmd(date_cmd, dry_run)
                    if out:
                        date_stdout = out
                        break
                if date_stdout:
                    # Parse notBefore and notAfter
                    not_before_match = re.search(r"notBefore=(.+)", date_stdout)
                    not_after_match = re.search(r"notAfter=(.+)", date_stdout)
                    issuer_match = re.search(r"issuer=.*CN\s*=\s*([^,/\n]+)", date_stdout)
                    subject_match = re.search(r"subject=.*CN\s*=\s*([^,/\n]+)", date_stdout)

                    if not_before_match:
                        try:
                            valid_from = datetime.strptime(
                                not_before_match.group(1).strip(),
                                "%b %d %H:%M:%S %Y %Z"
                            )
                        except ValueError:
                            pass

                    if not_after_match:
                        try:
                            valid_until = datetime.strptime(
                                not_after_match.group(1).strip(),
                                "%b %d %H:%M:%S %Y %Z"
                            )
                            dates_parsed = True
                        except ValueError:
                            pass

                    if issuer_match:
                        issuer = issuer_match.group(1).strip()
                    elif subject_match:
                        issuer = subject_match.group(1).strip()
            except Exception:
                pass

            if dates_parsed:
                days_until_expiry = (valid_until - now).days
                status = _evaluate_cert_status(days_until_expiry)
                days_until_expiry = max(0, days_until_expiry)
            else:
                # No parsed certificate lifetime -> keep as informational unknown instead of false critical.
                days_until_expiry = 9999
                status = DsmAlertLevel.INFO

            results.append(
                DsmCertificate(
                    cert_id=cert_id,
                    domain=desc,
                    issuer=issuer,
                    valid_from=valid_from,
                    valid_until=valid_until,
                    days_until_expiry=days_until_expiry,
                    status=status,
                    path=cert_path,
                    is_default=is_default,
                )
            )

    except Exception:
        pass

    return results


def get_expiring_certificates(dry_run: bool = False) -> list[DsmCertificate]:
    """Get certificates that are expiring soon (warning or critical)."""
    certs = list_certificates(dry_run)
    return [c for c in certs if c.status != DsmAlertLevel.INFO]
