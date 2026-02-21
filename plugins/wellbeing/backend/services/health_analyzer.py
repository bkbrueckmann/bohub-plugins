from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from app.services.data_store import read_previous, read_snapshot, snapshot_age_seconds, write_snapshot
from app.services.notification_service import send_notification


@dataclass
class HealthDelta:
    module: str
    severity: str
    category: str
    message: str
    old_value: Any
    new_value: Any
    timestamp: str


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _num(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _snapshot_age_deltas() -> list[HealthDelta]:
    expected = {
        "dsm_hardware": 180,
        "dsm_sources": 360,
        "dsm_certificates": 10800,
        "dsm_docker": 360,
        "dsm_logs": 360,
        "fritzbox": 360,
        "weather": 1800,
    }
    deltas: list[HealthDelta] = []
    now = _now_iso()
    for module, max_age in expected.items():
        age = snapshot_age_seconds(module)
        if age is None:
            continue
        if age > max_age:
            deltas.append(
                HealthDelta(
                    module="collector",
                    severity="warning",
                    category="freshness",
                    message=f"Snapshot '{module}' ist {age:.0f}s alt (erwartet < {max_age}s).",
                    old_value=max_age,
                    new_value=round(age, 1),
                    timestamp=now,
                )
            )
    return deltas


def _hardware_deltas_from_snapshots(
    current: dict[str, Any] | None,
    previous: dict[str, Any] | None,
) -> list[HealthDelta]:
    if not current or not previous:
        return []
    deltas: list[HealthDelta] = []
    now = _now_iso()

    for metric, label in (("cpu_temp_c", "CPU"), ("system_temp_c", "System")):
        cur = _num(current.get(metric))
        prev = _num(previous.get(metric))
        if cur is None or prev is None:
            continue
        jump = cur - prev
        if jump > 15:
            deltas.append(
                HealthDelta(
                    module="dsm",
                    severity="critical",
                    category="temperature",
                    message=f"{label}-Temperatur sprang um {jump:.1f} C ({prev:.1f} -> {cur:.1f}).",
                    old_value=prev,
                    new_value=cur,
                    timestamp=now,
                )
            )
        elif jump > 8:
            deltas.append(
                HealthDelta(
                    module="dsm",
                    severity="warning",
                    category="temperature",
                    message=f"{label}-Temperatur stieg deutlich um {jump:.1f} C.",
                    old_value=prev,
                    new_value=cur,
                    timestamp=now,
                )
            )

    cur_hdd = current.get("hdd_temps", {}) if isinstance(current.get("hdd_temps"), dict) else {}
    prev_hdd = previous.get("hdd_temps", {}) if isinstance(previous.get("hdd_temps"), dict) else {}
    for disk, current_temp in cur_hdd.items():
        cur = _num(current_temp)
        prev = _num(prev_hdd.get(disk))
        if cur is None or prev is None:
            continue
        jump = cur - prev
        if jump > 10:
            deltas.append(
                HealthDelta(
                    module="dsm",
                    severity="critical",
                    category="temperature",
                    message=f"Disk {disk}: Temperatursprung um {jump:.1f} C ({prev:.1f} -> {cur:.1f}).",
                    old_value=prev,
                    new_value=cur,
                    timestamp=now,
                )
            )

    cur_smart = current.get("smart", {}) if isinstance(current.get("smart"), dict) else {}
    prev_smart = previous.get("smart", {}) if isinstance(previous.get("smart"), dict) else {}
    for disk, cur_state in cur_smart.items():
        prev_state = prev_smart.get(disk)
        if prev_state is None or cur_state == prev_state:
            continue
        deltas.append(
            HealthDelta(
                module="dsm",
                severity="warning",
                category="smart",
                message=f"SMART-Status geaendert fuer {disk}: {prev_state} -> {cur_state}.",
                old_value=prev_state,
                new_value=cur_state,
                timestamp=now,
            )
        )

    current_status = str(current.get("overall_status", "")).strip().lower()
    previous_status = str(previous.get("overall_status", "")).strip().lower()
    if current_status and previous_status and current_status != previous_status:
        severity = "warning" if current_status in {"warning", "critical"} else "info"
        deltas.append(
            HealthDelta(
                module="dsm",
                severity=severity,
                category="status",
                message=f"DSM-Statuswechsel: {previous_status} -> {current_status}.",
                old_value=previous_status,
                new_value=current_status,
                timestamp=now,
            )
        )

    return deltas


def _certificate_deltas() -> list[HealthDelta]:
    current = read_snapshot("dsm_certificates") or {}
    certificates = current.get("certificates", current if isinstance(current, list) else [])
    if not isinstance(certificates, list):
        return []

    deltas: list[HealthDelta] = []
    now = _now_iso()
    for cert in certificates:
        if not isinstance(cert, dict):
            continue
        days = cert.get("days_until_expiry")
        if not isinstance(days, int):
            continue
        domain = str(cert.get("domain", "unknown")).strip() or "unknown"
        if days <= 7:
            deltas.append(
                HealthDelta(
                    module="dsm",
                    severity="critical",
                    category="certificate",
                    message=f"Zertifikat {domain} laeuft in {days} Tagen ab.",
                    old_value=days,
                    new_value=days,
                    timestamp=now,
                )
            )
        elif days <= 30:
            deltas.append(
                HealthDelta(
                    module="dsm",
                    severity="warning",
                    category="certificate",
                    message=f"Zertifikat {domain}: Restlaufzeit {days} Tage.",
                    old_value=days,
                    new_value=days,
                    timestamp=now,
                )
            )
    return deltas


def _fritzbox_deltas_from_snapshots(
    current: dict[str, Any] | None,
    previous: dict[str, Any] | None,
) -> list[HealthDelta]:
    if not current:
        return []
    deltas: list[HealthDelta] = []
    now = _now_iso()

    cur_status = current.get("status", {}) if isinstance(current.get("status"), dict) else {}
    prev_status = previous.get("status", {}) if previous and isinstance(previous.get("status"), dict) else {}
    cur_online = cur_status.get("internet_online", current.get("internet_online"))
    prev_online = prev_status.get("internet_online", previous.get("internet_online") if previous else None)
    if prev_online is True and cur_online is False:
        deltas.append(
            HealthDelta(
                module="fritzbox",
                severity="critical",
                category="connectivity",
                message="FritzBox meldet Internet-Ausfall (war zuvor online).",
                old_value=True,
                new_value=False,
                timestamp=now,
            )
        )
    return deltas


def _collector_error_deltas() -> list[HealthDelta]:
    now = _now_iso()
    modules = [
        "dsm_hardware",
        "dsm_sources",
        "dsm_certificates",
        "dsm_docker",
        "dsm_logs",
        "fritzbox",
        "weather",
        "network_scan",
        "maintenance",
        "cve_scan",
        "selfheal",
    ]
    deltas: list[HealthDelta] = []
    for module in modules:
        snapshot = read_snapshot(module)
        if not isinstance(snapshot, dict):
            continue
        if snapshot.get("ok") is False:
            deltas.append(
                HealthDelta(
                    module=module,
                    severity="warning",
                    category="collector",
                    message=f"Collector '{module}' meldet Fehler: {snapshot.get('error', 'unknown')}",
                    old_value=None,
                    new_value=snapshot.get("error"),
                    timestamp=now,
                )
            )
    return deltas


def _status_from_deltas(deltas: list[HealthDelta]) -> str:
    if any(delta.severity == "critical" for delta in deltas):
        return "critical"
    if any(delta.severity == "warning" for delta in deltas):
        return "degraded"
    return "healthy"


def _snapshot_ages() -> dict[str, float | None]:
    modules = [
        "dsm_hardware",
        "dsm_sources",
        "dsm_certificates",
        "dsm_docker",
        "dsm_logs",
        "dsm_dust",
        "fritzbox",
        "weather",
        "network_scan",
        "maintenance",
        "cve_scan",
        "selfheal",
    ]
    return {
        module: round(age, 1) if age is not None else None
        for module in modules
        for age in [snapshot_age_seconds(module)]
    }


def _maybe_notify(deltas: list[HealthDelta], previous_health: dict[str, Any] | None) -> None:
    previous_critical = set()
    previous_warning = set()
    if isinstance(previous_health, dict):
        for entry in previous_health.get("deltas", []):
            if isinstance(entry, dict):
                message = str(entry.get("message", "")).strip()
                severity = str(entry.get("severity", "")).strip().lower()
                if message and severity == "critical":
                    previous_critical.add(message)
                if message and severity == "warning":
                    previous_warning.add(message)

    critical_messages = [delta.message for delta in deltas if delta.severity == "critical"]
    warning_messages = [delta.message for delta in deltas if delta.severity == "warning"]

    critical_set = set(critical_messages)
    warning_set = set(warning_messages)

    if critical_set and critical_set != previous_critical:
        send_notification("bohub: Kritischer Zustand!", "\n".join(critical_messages), priority="urgent")
        return

    if len(warning_messages) > 3 and warning_set != previous_warning:
        send_notification("bohub: Mehrere Warnungen", "\n".join(warning_messages[:8]), priority="default")


def evaluate() -> dict[str, Any]:
    current_hardware = read_snapshot("dsm_hardware")
    previous_hardware = read_previous("dsm_hardware")
    current_fritzbox = read_snapshot("fritzbox")
    previous_fritzbox = read_previous("fritzbox")
    previous_health = read_snapshot("health_status")

    deltas: list[HealthDelta] = []
    deltas.extend(_hardware_deltas_from_snapshots(current_hardware, previous_hardware))
    deltas.extend(_certificate_deltas())
    deltas.extend(_fritzbox_deltas_from_snapshots(current_fritzbox, previous_fritzbox))
    deltas.extend(_snapshot_age_deltas())
    deltas.extend(_collector_error_deltas())

    status = _status_from_deltas(deltas)
    result = {
        "status": status,
        "deltas": [asdict(delta) for delta in deltas],
        "evaluated_at": _now_iso(),
        "snapshot_ages": _snapshot_ages(),
        "counts": {
            "critical": len([delta for delta in deltas if delta.severity == "critical"]),
            "warning": len([delta for delta in deltas if delta.severity == "warning"]),
            "info": len([delta for delta in deltas if delta.severity == "info"]),
        },
    }
    write_snapshot("health_status", result)
    _maybe_notify(deltas, previous_health if isinstance(previous_health, dict) else None)
    return result
