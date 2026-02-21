from __future__ import annotations

from app.services.solar_service import schedule_tasks_by_solar


def build_schedule(tasks: list[str]) -> list[dict]:
    plans = schedule_tasks_by_solar(tasks)
    return [item.model_dump() for item in plans]
