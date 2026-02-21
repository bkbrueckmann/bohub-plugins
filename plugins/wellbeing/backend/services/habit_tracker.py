from __future__ import annotations

from datetime import datetime

from app.services.wellbeing_system import add_habit_event, habit_summary, list_habit_events


__all__ = [
    "add_habit_event",
    "list_habit_events",
    "habit_summary",
    "seed_habit",
]


def seed_habit(name: str, when: datetime | None = None) -> dict:
    return add_habit_event(habit=name, status="done", timestamp=when)
