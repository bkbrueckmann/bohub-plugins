from __future__ import annotations

from app.services.wellbeing_system import wellbeing_dashboard


__all__ = ["wellbeing_dashboard", "get_wellbeing_dashboard"]


def get_wellbeing_dashboard() -> dict:
    return wellbeing_dashboard()
