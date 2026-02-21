from __future__ import annotations

from app.services.offline_help import get_offline_help_entries


def list_help_articles() -> list[dict]:
    return [entry.model_dump() for entry in get_offline_help_entries()]
