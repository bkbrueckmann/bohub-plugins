from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.core.limiting import limiter, rate_limits
from app.services.solar_scheduler import build_schedule
from app.services.solar_service import get_solar_forecast, predict_solar_window

router = APIRouter(prefix="/api/solar", tags=["solar"])


@router.get("/forecast")
@limiter.limit(rate_limits.read_endpoints)
async def solar_forecast(request: Request, hours: int = Query(default=12, ge=1, le=48)) -> dict:
    return {"hours": hours, "forecast": [item.model_dump() for item in get_solar_forecast(hours=hours)]}


@router.get("/window")
@limiter.limit(rate_limits.read_endpoints)
async def solar_window(request: Request, min_power_watts: float = Query(default=300.0, ge=0.0)) -> dict:
    return predict_solar_window(min_power_watts=min_power_watts)


@router.post("/schedule")
@limiter.limit(rate_limits.write_endpoints)
async def solar_schedule(request: Request, tasks: list[str]) -> dict:
    plans = build_schedule(tasks)
    return {"count": len(plans), "plans": plans}
