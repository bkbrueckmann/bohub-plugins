"""Weather plugin – API routes."""
from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.core.limiting import limiter, rate_limits
from app.services.weather_client import (
    get_weather_forecast,
    get_weather_overview,
    get_weather_sources_status,
)
from app.services.health_widgets import get_dwd_warnings

router = APIRouter(prefix="/api/weather", tags=["weather"])


@router.get("/forecast")
@limiter.limit(rate_limits.read_endpoints)
async def weather_forecast(request: Request, hours: int = Query(default=12, ge=1, le=72)) -> dict:
    forecast = get_weather_forecast(hours=hours)
    return {"hours": hours, "forecast": [item.model_dump() for item in forecast]}


@router.get("/overview")
@limiter.limit(rate_limits.read_endpoints)
async def weather_overview(request: Request, hours: int = Query(default=24, ge=1, le=72)) -> dict:
    return get_weather_overview(hours=hours)


@router.get("/sources")
@limiter.limit(rate_limits.read_endpoints)
async def weather_sources(request: Request, hours: int = Query(default=24, ge=1, le=72)) -> dict:
    return get_weather_sources_status(hours=hours)


@router.get("/warnings")
@limiter.limit(rate_limits.read_endpoints)
async def weather_warnings(request: Request) -> dict:
    return get_dwd_warnings()
