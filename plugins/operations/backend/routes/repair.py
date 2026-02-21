from fastapi import APIRouter, Body, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.repair import RepairJob
from app.services.crashloop_detector import detect_crashloops
from ..services.repair_runner import run_repair, run_scheduled_repair_cycle

router = APIRouter(prefix="/api/repair", tags=["repair"], dependencies=[Depends(require_role(Role.readonly))])


@router.post("/detect")
@limiter.limit(rate_limits.read_endpoints)
async def detect_repair_jobs(request: Request, service_states: list[dict] = Body(...)) -> dict:
    jobs = detect_crashloops(service_states)
    return {"total": len(jobs), "jobs": [job.model_dump() for job in jobs]}


@router.post("/run", response_model=RepairJob)
@limiter.limit(rate_limits.write_endpoints)
async def run_repair_job(
    request: Request,
    payload: RepairJob = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> RepairJob:
    return run_repair(payload)


@router.post("/scheduled-cycle")
@limiter.limit(rate_limits.write_endpoints)
async def run_cycle(
    request: Request,
    service_states: list[dict] = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    jobs = run_scheduled_repair_cycle(service_states)
    return {"total": len(jobs), "jobs": [job.model_dump() for job in jobs]}
