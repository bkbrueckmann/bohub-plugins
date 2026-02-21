from fastapi import APIRouter, Request

from app.core.limiting import limiter, rate_limits
from app.services.achievements import achievement_timeline

router = APIRouter(prefix="/api/achievements", tags=["achievements"])


@router.get("/timeline")
@limiter.limit(rate_limits.read_endpoints)
async def timeline(request: Request) -> dict:
    return achievement_timeline()
