from fastapi import APIRouter, Body, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.self_heal_engine import run_cycle as run_engine_cycle
from app.services.self_heal_engine import status as engine_status
from app.services.self_heal import detect_issues, get_action_history, propose_action

router = APIRouter(prefix="/api/selfheal", tags=["selfheal"], dependencies=[Depends(require_role(Role.readonly))])


@router.get("/status")
@limiter.limit(rate_limits.read_endpoints)
async def status(request: Request) -> dict:
    return engine_status()


@router.get("/history")
@limiter.limit(rate_limits.read_endpoints)
async def history(request: Request, limit: int = 50) -> dict:
    items = get_action_history(limit=max(1, min(limit, 200)))
    return {"total": len(items), "items": items}


@router.post("/detect")
@limiter.limit(rate_limits.read_endpoints)
async def detect(request: Request) -> dict:
    issues = await detect_issues()
    return {"total": len(issues), "issues": [item.model_dump() for item in issues]}


@router.post("/propose")
@limiter.limit(rate_limits.read_endpoints)
async def propose(request: Request, signal: str = Body(..., embed=True)) -> dict:
    return propose_action(signal)


@router.post("/run-cycle")
@limiter.limit(rate_limits.write_endpoints)
async def run_cycle(request: Request, _user=Depends(require_role(Role.admin))) -> dict:
    return await run_engine_cycle()
