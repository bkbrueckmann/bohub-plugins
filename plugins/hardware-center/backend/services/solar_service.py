from __future__ import annotations

from datetime import datetime, timedelta

from app.models.energy import SolarForecastPoint, SolarTaskPlan


def get_solar_forecast(hours: int = 12) -> list[SolarForecastPoint]:
    now = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    result: list[SolarForecastPoint] = []
    for offset in range(hours):
        start = now + timedelta(hours=offset)
        end = start + timedelta(hours=1)
        # simple daylight curve: peak around noon
        hour = start.hour
        daylight_factor = max(0.0, 1.0 - (abs(12 - hour) / 8.0))
        power = round(80 + 520 * daylight_factor, 2)
        result.append(
            SolarForecastPoint(
                start=start,
                end=end,
                power_watts=power,
                energy_kwh=round(power / 1000.0, 3),
            )
        )
    return result


def predict_solar_window(min_power_watts: float = 300.0) -> dict:
    forecast = get_solar_forecast(hours=12)
    best = [point for point in forecast if point.power_watts >= min_power_watts]
    if not best:
        return {"window_found": False, "items": []}
    return {
        "window_found": True,
        "from": best[0].start.isoformat(),
        "to": best[-1].end.isoformat(),
        "items": [item.model_dump() for item in best],
    }


def schedule_tasks_by_solar(task_names: list[str]) -> list[SolarTaskPlan]:
    forecast = sorted(get_solar_forecast(hours=12), key=lambda item: item.power_watts, reverse=True)
    if not forecast:
        return []
    plans: list[SolarTaskPlan] = []
    for idx, task_name in enumerate(task_names):
        point = forecast[min(idx, len(forecast) - 1)]
        plans.append(
            SolarTaskPlan(
                task_name=task_name,
                scheduled_start=point.start,
                expected_power_watts=point.power_watts,
            )
        )
    return plans

