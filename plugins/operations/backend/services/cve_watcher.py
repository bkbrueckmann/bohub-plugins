from __future__ import annotations

from app.services.cve_scanner import run_daily_scan


async def run_watch_cycle() -> dict:
    result = await run_daily_scan()
    return result.model_dump()
