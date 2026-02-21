from __future__ import annotations

from app.services.offline_help import search_offline_help


def render_answer(query: str) -> dict:
    result = search_offline_help(query)
    return result.model_dump()
