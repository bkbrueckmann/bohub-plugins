from fastapi import APIRouter, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.cve import CVEScanResult
from ..services.cve_scanner import run_cve_scan
from ..services.cve_watcher import run_watch_cycle

router = APIRouter(prefix="/api/cve", tags=["cve"], dependencies=[Depends(require_role(Role.readonly))])


@router.get("/scan", response_model=CVEScanResult)
@limiter.limit(rate_limits.read_endpoints)
async def scan_cves(request: Request) -> CVEScanResult:
    return await run_cve_scan()


@router.post("/daily-scan", response_model=CVEScanResult)
@limiter.limit(rate_limits.write_endpoints)
async def daily_scan(
    request: Request,
    _user=Depends(require_role(Role.admin)),
) -> CVEScanResult:
    payload = await run_watch_cycle()
    return CVEScanResult.model_validate(payload)
