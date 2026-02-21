"""API Health Check routes – dashboard + manual trigger."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from plugins.monitoring.backend.services.health_checker import health_checker

router = APIRouter(prefix="/api/health", tags=["monitoring"])


@router.get("/dashboard")
@limiter.limit(rate_limits.read_endpoints)
async def health_dashboard(
    request: Request,
    _user=Depends(require_role(Role.readonly)),
) -> dict:
    """Return current API health status for all monitored endpoints."""
    return health_checker.get_dashboard()


@router.post("/test-now")
@limiter.limit(rate_limits.write_endpoints)
async def health_test_now(
    request: Request,
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Trigger an immediate health check for all endpoints (admin only)."""
    results = await health_checker.check_all_apis()
    return {"triggered": True, "results": results}
