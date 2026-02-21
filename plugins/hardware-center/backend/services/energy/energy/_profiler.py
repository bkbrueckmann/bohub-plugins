from __future__ import annotations

from app.services.energy_monitor import get_stats


def profile(hours: int = 24) -> dict:
    return get_stats(hours=hours)
