from __future__ import annotations

from app.services.self_heal import run_heal_cycle


async def run() -> dict:
    return await run_heal_cycle()
