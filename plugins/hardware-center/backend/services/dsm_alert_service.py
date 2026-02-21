"""DSM Alert Service - Generate alerts for critical conditions."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.models.dsm import (
    DsmAlert,
    DsmAlertLevel,
    DsmCertificate,
    DsmDustAnalysis,
    DsmFanReading,
    DsmTemperature,
)
from app.services.settings_service import get_settings

_ACTIVE_ALERTS: dict[str, DsmAlert] = {}


def _dsm_settings() -> dict[str, Any]:
    return get_settings("dsm")


def _get_thresholds() -> dict[str, Any]:
    cfg = _dsm_settings()
    return cfg.get("thresholds", {})


def _create_alert(
    level: DsmAlertLevel,
    category: str,
    title: str,
    detail: str,
    eli5: str,
) -> DsmAlert:
    alert_id = str(uuid.uuid4())[:8]
    return DsmAlert(
        alert_id=alert_id,
        level=level,
        category=category,
        title=title,
        detail=detail,
        eli5_explanation=eli5,
        timestamp=datetime.utcnow(),
        acknowledged=False,
    )


def evaluate_temperature_alerts(temperatures: list[DsmTemperature]) -> list[DsmAlert]:
    """Generate alerts for temperature issues."""
    alerts: list[DsmAlert] = []

    for temp in temperatures:
        if temp.status == DsmAlertLevel.CRITICAL:
            alerts.append(
                _create_alert(
                    level=DsmAlertLevel.CRITICAL,
                    category="temperature",
                    title=f"{temp.sensor_name} Temperatur kritisch",
                    detail=f"{temp.sensor_name}: {temp.temperature_c}°C (Grenzwert: {temp.threshold_critical_c}°C)",
                    eli5=f"Dein NAS-{temp.sensor_name} ist zu heiss! Das kann zu Schaeden fuehren.",
                )
            )
        elif temp.status == DsmAlertLevel.WARNING:
            alerts.append(
                _create_alert(
                    level=DsmAlertLevel.WARNING,
                    category="temperature",
                    title=f"{temp.sensor_name} Temperatur erhoeht",
                    detail=f"{temp.sensor_name}: {temp.temperature_c}°C (Warnung ab: {temp.threshold_warning_c}°C)",
                    eli5=f"Dein NAS-{temp.sensor_name} wird warm. Noch kein Problem, aber beobachten.",
                )
            )

    return alerts


def evaluate_fan_alerts(fans: list[DsmFanReading]) -> list[DsmAlert]:
    """Generate alerts for fan issues."""
    alerts: list[DsmAlert] = []
    thresholds = _get_thresholds().get("fan", {})
    min_rpm = thresholds.get("min_rpm", 500)
    max_rpm = thresholds.get("max_rpm", 4000)

    for fan in fans:
        if fan.rpm < min_rpm and fan.rpm > 0:
            alerts.append(
                _create_alert(
                    level=DsmAlertLevel.CRITICAL,
                    category="fan",
                    title=f"{fan.fan_name} zu langsam",
                    detail=f"{fan.fan_name}: {fan.rpm} RPM (Minimum: {min_rpm} RPM)",
                    eli5="Ein Luefter dreht zu langsam - moeglicherweise defekt oder blockiert!",
                )
            )
        elif fan.rpm == 0:
            alerts.append(
                _create_alert(
                    level=DsmAlertLevel.CRITICAL,
                    category="fan",
                    title=f"{fan.fan_name} gestoppt",
                    detail=f"{fan.fan_name}: 0 RPM - Luefter steht!",
                    eli5="Ein Luefter steht still! Sofort pruefen, sonst droht Ueberhitzung.",
                )
            )
        elif fan.rpm > max_rpm:
            alerts.append(
                _create_alert(
                    level=DsmAlertLevel.WARNING,
                    category="fan",
                    title=f"{fan.fan_name} ungewoehnlich schnell",
                    detail=f"{fan.fan_name}: {fan.rpm} RPM (Normal max: {max_rpm} RPM)",
                    eli5="Ein Luefter dreht sehr schnell - das NAS koennte zu warm sein.",
                )
            )

    return alerts


def evaluate_certificate_alerts(certificates: list[DsmCertificate]) -> list[DsmAlert]:
    """Generate alerts for expiring certificates."""
    alerts: list[DsmAlert] = []

    for cert in certificates:
        if cert.status == DsmAlertLevel.CRITICAL:
            alerts.append(
                _create_alert(
                    level=DsmAlertLevel.CRITICAL,
                    category="certificate",
                    title=f"SSL-Zertifikat laeuft bald ab",
                    detail=f"{cert.domain}: Laeuft in {cert.days_until_expiry} Tagen ab",
                    eli5="Ein Sicherheitszertifikat laeuft bald ab! Websites koennten als unsicher markiert werden.",
                )
            )
        elif cert.status == DsmAlertLevel.WARNING:
            alerts.append(
                _create_alert(
                    level=DsmAlertLevel.WARNING,
                    category="certificate",
                    title=f"SSL-Zertifikat Erneuerung steht an",
                    detail=f"{cert.domain}: Laeuft in {cert.days_until_expiry} Tagen ab",
                    eli5="Ein Sicherheitszertifikat sollte bald erneuert werden.",
                )
            )

    return alerts


def evaluate_dust_alerts(dust_analysis: DsmDustAnalysis | None) -> list[DsmAlert]:
    """Generate alerts for dust buildup."""
    alerts: list[DsmAlert] = []

    if not dust_analysis:
        return alerts

    if dust_analysis.dust_risk_score >= 0.7:
        alerts.append(
            _create_alert(
                level=DsmAlertLevel.WARNING,
                category="dust",
                title="Staubansammlung wahrscheinlich",
                detail=f"RPM gestiegen um {dust_analysis.rpm_increase_percent:.1f}%",
                eli5=dust_analysis.explanation,
            )
        )
    elif dust_analysis.dust_risk_score >= 0.9:
        alerts.append(
            _create_alert(
                level=DsmAlertLevel.CRITICAL,
                category="dust",
                title="Starke Staubansammlung",
                detail=f"RPM gestiegen um {dust_analysis.rpm_increase_percent:.1f}% - Reinigung dringend empfohlen",
                eli5=dust_analysis.explanation,
            )
        )

    return alerts


def evaluate_all_alerts(
    temperatures: list[DsmTemperature],
    fans: list[DsmFanReading],
    certificates: list[DsmCertificate],
    dust_analysis: DsmDustAnalysis | None,
) -> list[DsmAlert]:
    """Evaluate all alert conditions and return active alerts."""
    alerts: list[DsmAlert] = []

    alerts.extend(evaluate_temperature_alerts(temperatures))
    alerts.extend(evaluate_fan_alerts(fans))
    alerts.extend(evaluate_certificate_alerts(certificates))
    alerts.extend(evaluate_dust_alerts(dust_analysis))

    # Update global state
    global _ACTIVE_ALERTS
    _ACTIVE_ALERTS = {a.alert_id: a for a in alerts}

    return alerts


def get_active_alerts() -> list[DsmAlert]:
    """Get all currently active alerts."""
    return list(_ACTIVE_ALERTS.values())


def acknowledge_alert(alert_id: str) -> bool:
    """Acknowledge an alert by ID."""
    if alert_id in _ACTIVE_ALERTS:
        _ACTIVE_ALERTS[alert_id].acknowledged = True
        return True
    return False


def get_alert_summary() -> dict[str, Any]:
    """Get summary of active alerts."""
    alerts = get_active_alerts()
    return {
        "total": len(alerts),
        "critical": len([a for a in alerts if a.level == DsmAlertLevel.CRITICAL]),
        "warning": len([a for a in alerts if a.level == DsmAlertLevel.WARNING]),
        "info": len([a for a in alerts if a.level == DsmAlertLevel.INFO]),
        "unacknowledged": len([a for a in alerts if not a.acknowledged]),
    }
