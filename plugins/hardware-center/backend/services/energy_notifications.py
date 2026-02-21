from __future__ import annotations

from app.models.energy import EnergyAlert, EnergyMetric


def alerts_for_anomalies(metrics: list[EnergyMetric]) -> list[EnergyAlert]:
    if len(metrics) < 2:
        return []
    alerts: list[EnergyAlert] = []
    baseline = sum(item.power_watts for item in metrics[:-1]) / max(1, len(metrics) - 1)
    latest = metrics[-1]
    if baseline > 0 and latest.power_watts > baseline * 1.45:
        alerts.append(
            EnergyAlert(
                level="warning",
                title="Anomalie erkannt",
                detail=f"Sprung von {baseline:.1f}W auf {latest.power_watts:.1f}W",
            )
        )
    return alerts


def threshold_warnings(current_power_watts: float, warning_watts: float = 180.0, critical_watts: float = 250.0) -> list[EnergyAlert]:
    alerts: list[EnergyAlert] = []
    if current_power_watts >= critical_watts:
        alerts.append(
            EnergyAlert(
                level="critical",
                title="Kritische Last",
                detail=f"Leistung {current_power_watts:.1f}W ueber kritischem Schwellwert {critical_watts:.1f}W",
            )
        )
    elif current_power_watts >= warning_watts:
        alerts.append(
            EnergyAlert(
                level="warning",
                title="Erhoehte Last",
                detail=f"Leistung {current_power_watts:.1f}W ueber Warnschwellwert {warning_watts:.1f}W",
            )
        )
    return alerts

