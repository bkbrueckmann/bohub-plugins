from __future__ import annotations

from app.jobs.maintenance_jobs import run_prediction_jobs
from app.services.energy_monitor import collect_energy_metric, get_metrics, get_stats
from app.services.energy_notifications import alerts_for_anomalies, threshold_warnings
from app.services.smart_home_bridge import get_overview
from app.services.solar_service import predict_solar_window
from app.services.thermal_logic import analyze_temperature, detect_overheating
from app.services.weather_client import get_weather_forecast


def aggregate_energy_modules() -> dict:
    collected = collect_energy_metric(source="energy-system")
    metrics = get_metrics(hours=24)
    latest = metrics[-1] if metrics else collected["metric"]
    warnings = threshold_warnings(latest.power_watts)
    anomaly_alerts = alerts_for_anomalies(metrics)
    maintenance = run_prediction_jobs()
    weather = get_weather_forecast(hours=6)
    solar_window = predict_solar_window(min_power_watts=300.0)
    smart_home = get_overview()
    thermal_readings = [42.0, 46.5, 50.2, 53.1]
    thermal = {
        "analysis": analyze_temperature(thermal_readings),
        "overheating": detect_overheating(thermal_readings, threshold_c=75.0),
    }

    return {
        "metrics": [item.model_dump() for item in metrics[-48:]],
        "stats": get_stats(hours=24),
        "latest_event": collected["event"].model_dump(),
        "weather": [item.model_dump() for item in weather],
        "solar_window": solar_window,
        "smart_home": smart_home,
        "thermal": thermal,
        "maintenance": maintenance,
        "notifications": [item.model_dump() for item in warnings + anomaly_alerts],
    }


def run_integration_test() -> dict:
    payload = aggregate_energy_modules()
    required = {
        "metrics",
        "stats",
        "latest_event",
        "weather",
        "solar_window",
        "smart_home",
        "thermal",
        "maintenance",
        "notifications",
    }
    missing = sorted(required - set(payload.keys()))
    return {"ok": not missing, "missing": missing, "keys": sorted(payload.keys())}

