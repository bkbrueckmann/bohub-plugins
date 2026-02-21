from fastapi import APIRouter, Body, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.backup import RestoreTestRun
from ..services.backup import backup_key_status
from ..services.backup_auditor import run_weekly_audit
from ..services.backup_registry import list_registered_backups
from app.services.restore_tester import run_restore_test

router = APIRouter(prefix="/api/backups", tags=["backups"], dependencies=[Depends(require_role(Role.readonly))])


@router.get("/audit")
@limiter.limit(rate_limits.read_endpoints)
async def audit(request: Request) -> dict:
    jobs = run_weekly_audit()
    registry = list_registered_backups()
    return {
        "total": len(jobs),
        "jobs": [job.model_dump() for job in jobs],
        "registry_total": len(registry),
        "registry": registry,
    }


@router.get("/registry")
@limiter.limit(rate_limits.read_endpoints)
async def registry(request: Request) -> dict:
    entries = list_registered_backups()
    return {"total": len(entries), "entries": entries}


@router.get("/encryption-status")
@limiter.limit(rate_limits.read_endpoints)
async def encryption_status(request: Request) -> dict:
    return backup_key_status()


@router.post("/restore-test", response_model=RestoreTestRun)
@limiter.limit(rate_limits.write_endpoints)
async def restore_test(
    request: Request,
    backup_name: str = Body(..., embed=True),
    dry_run: bool = Body(True, embed=True),
    _user=Depends(require_role(Role.admin)),
) -> RestoreTestRun:
    return run_restore_test(backup_name=backup_name, dry_run=dry_run)
