"""DSM Dust Analyzer - Detects dust buildup through fan RPM trends."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.models.dsm import DsmDustAnalysis, DsmFanReading
from app.services.dsm_monitor import get_fan_history
from app.services.settings_service import get_settings


def _dsm_settings() -> dict[str, Any]:
    return get_settings("dsm")


def _get_dust_thresholds() -> dict[str, float]:
    cfg = _dsm_settings()
    thresholds = cfg.get("thresholds", {}).get("dust", {})
    return {
        "warning_percent": thresholds.get("warning_percent", 10.0),
        "critical_percent": thresholds.get("critical_percent", 25.0),
        "analysis_window_days": thresholds.get("analysis_window_days", 30),
    }


def _calculate_average_rpm(readings: list[DsmFanReading]) -> float:
    if not readings:
        return 0.0
    return sum(r.rpm for r in readings) / len(readings)


def _filter_by_time_window(
    readings: list[DsmFanReading],
    start_days_ago: int,
    end_days_ago: int,
) -> list[DsmFanReading]:
    now = datetime.utcnow()
    start_time = now - timedelta(days=start_days_ago)
    end_time = now - timedelta(days=end_days_ago)

    return [r for r in readings if end_time <= r.timestamp <= start_time]


def _determine_trend(recent_rpm: float, baseline_rpm: float) -> str:
    if baseline_rpm == 0:
        return "stable"
    diff_percent = ((recent_rpm - baseline_rpm) / baseline_rpm) * 100
    if diff_percent > 5:
        return "rising"
    if diff_percent < -5:
        return "falling"
    return "stable"


def analyze_dust(fan_id: str | None = None) -> DsmDustAnalysis | None:
    """
    Analyze fan RPM trends to detect dust buildup.

    Algorithm:
    - Compare average RPM from last 7 days vs baseline (30 days ago)
    - If RPM increased >10% at similar temps = dust warning
    - If RPM increased >25% = dust critical (cleaning recommended)
    """
    history = get_fan_history()
    if not history:
        return None

    # Filter by fan_id if specified
    if fan_id:
        history = [r for r in history if r.fan_id == fan_id]

    if not history:
        return None

    thresholds = _get_dust_thresholds()
    analysis_window = int(thresholds["analysis_window_days"])

    # Recent readings (last 7 days)
    recent_readings = _filter_by_time_window(history, 7, 0)

    # Baseline readings (around 30 days ago, 7-day window)
    baseline_readings = _filter_by_time_window(history, analysis_window, analysis_window - 7)

    recent_rpm = _calculate_average_rpm(recent_readings)
    baseline_rpm = _calculate_average_rpm(baseline_readings)

    # Calculate increase percentage
    if baseline_rpm > 0:
        rpm_increase_percent = ((recent_rpm - baseline_rpm) / baseline_rpm) * 100
    else:
        rpm_increase_percent = 0.0

    # Determine dust risk
    warning_threshold = thresholds["warning_percent"]
    critical_threshold = thresholds["critical_percent"]

    if rpm_increase_percent >= critical_threshold:
        dust_risk_score = 0.9
        explanation = (
            "Die Luefter drehen deutlich schneller als frueher bei gleicher "
            "Temperatur. Das deutet stark auf Staubansammlung hin. "
            "Empfehlung: NAS reinigen, Luefter und Kuehlrippen absaugen."
        )
    elif rpm_increase_percent >= warning_threshold:
        dust_risk_score = 0.5
        explanation = (
            "Die Luefter arbeiten etwas haerter als gewoehnlich. "
            "Moegliche Staubablagerung - bei Gelegenheit reinigen."
        )
    elif rpm_increase_percent < 0:
        dust_risk_score = 0.0
        explanation = (
            "Die Luefter drehen langsamer als frueher - das ist positiv. "
            "Entweder wurde gereinigt oder die Last ist geringer."
        )
    else:
        dust_risk_score = rpm_increase_percent / warning_threshold * 0.3
        explanation = "Luefter arbeiten normal. Keine Staubprobleme erkennbar."

    trend = _determine_trend(recent_rpm, baseline_rpm)

    target_fan_id = fan_id or (history[0].fan_id if history else "unknown")

    return DsmDustAnalysis(
        fan_id=target_fan_id,
        average_rpm_recent=round(recent_rpm, 1),
        average_rpm_baseline=round(baseline_rpm, 1),
        rpm_increase_percent=round(rpm_increase_percent, 1),
        dust_risk_score=round(min(1.0, max(0.0, dust_risk_score)), 2),
        trend=trend,
        explanation=explanation,
    )


def get_dust_summary() -> dict[str, Any]:
    """Get dust analysis summary for all fans."""
    history = get_fan_history()
    if not history:
        return {
            "status": "no_data",
            "message": "Keine Luefter-Daten vorhanden. Daten werden nach einigen Tagen verfuegbar.",
        }

    # Get unique fan IDs
    fan_ids = list(set(r.fan_id for r in history))

    analyses = []
    for fid in fan_ids:
        analysis = analyze_dust(fid)
        if analysis:
            analyses.append(analysis)

    if not analyses:
        return {
            "status": "insufficient_data",
            "message": "Noch nicht genug historische Daten fuer Staub-Analyse.",
        }

    # Overall risk is the highest individual risk
    max_risk = max(a.dust_risk_score for a in analyses)
    overall_trend = "stable"
    if any(a.trend == "rising" for a in analyses):
        overall_trend = "rising"
    elif all(a.trend == "falling" for a in analyses):
        overall_trend = "falling"

    return {
        "status": "ok",
        "overall_risk_score": max_risk,
        "overall_trend": overall_trend,
        "fan_analyses": [a.model_dump() for a in analyses],
    }
