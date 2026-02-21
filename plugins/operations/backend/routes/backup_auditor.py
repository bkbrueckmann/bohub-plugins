from fastapi import APIRouter, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from ..services.backup_auditor import run_weekly_audit

router = APIRouter(prefix="/api/backup-auditor", tags=["backup-auditor"], dependencies=[Depends(require_role(Role.readonly))])


@router.get("/weekly")
@limiter.limit(rate_limits.read_endpoints)
async def weekly(request: Request) -> dict:
    jobs = run_weekly_audit()
    return {"total": len(jobs), "jobs": [job.model_dump() for job in jobs]}
