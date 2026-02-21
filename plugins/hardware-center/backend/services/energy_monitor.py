from __future__ import annotations

from datetime import datetime, timedelta

import psutil

from app.models.energy import EnergyEvent, EnergyMetric

_ENERGY_METRICS: list[EnergyMetric] = []
_MAX_METRICS = 4000


def read_power_usage() -> float:
    cpu_percent = float(psutil.cpu_percent(interval=None))
    memory_percent = float(psutil.virtual_memory().percent)
    # Pragmatic estimate for hosts without direct watt sensors.
    estimated_power = 25.0 + (cpu_percent * 1.8) + (memory_percent * 0.45)
    return round(max(0.0, estimated_power), 2)


def store_metrics(metric: EnergyMetric) -> EnergyMetric:
    _ENERGY_METRICS.append(metric)
    if len(_ENERGY_METRICS) > _MAX_METRICS:
        del _ENERGY_METRICS[: len(_ENERGY_METRICS) - _MAX_METRICS]
    return metric


def emit_energy_event(metric: EnergyMetric) -> EnergyEvent:
    if metric.power_watts >= 250:
        return EnergyEvent(level="critical", message="Energieverbrauch kritisch hoch", power_watts=metric.power_watts)
    if metric.power_watts >= 180:
        return EnergyEvent(level="warning", message="Energieverbrauch erhoeht", power_watts=metric.power_watts)
    return EnergyEvent(level="info", message="Energieverbrauch normal", power_watts=metric.power_watts)


def collect_energy_metric(source: str = "system") -> dict:
    cpu_percent = float(psutil.cpu_percent(interval=None))
    memory_percent = float(psutil.virtual_memory().percent)
    metric = EnergyMetric(
        power_watts=read_power_usage(),
        cpu_percent=round(cpu_percent, 2),
        memory_percent=round(memory_percent, 2),
        source=source,
    )
    stored = store_metrics(metric)
    event = emit_energy_event(stored)
    return {"metric": stored, "event": event}


def get_metrics(hours: int = 24) -> list[EnergyMetric]:
    if not _ENERGY_METRICS:
        return []
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    return [metric for metric in _ENERGY_METRICS if metric.timestamp >= cutoff]


def get_stats(hours: int = 24) -> dict:
    metrics = get_metrics(hours=hours)
    if not metrics:
        return {
            "count": 0,
            "average_watts": 0.0,
            "peak_watts": 0.0,
            "total_kwh": 0.0,
            "hours": hours,
        }
    average_watts = sum(item.power_watts for item in metrics) / len(metrics)
    peak = max(item.power_watts for item in metrics)
    total_watt_seconds = sum(item.power_watts * item.interval_seconds for item in metrics)
    total_kwh = total_watt_seconds / 3_600_000
    return {
        "count": len(metrics),
        "average_watts": round(average_watts, 2),
        "peak_watts": round(peak, 2),
        "total_kwh": round(total_kwh, 3),
        "hours": hours,
    }


def reset_energy_state() -> None:
    _ENERGY_METRICS.clear()

