from fastapi import APIRouter, Body, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.chat import ChatActionPlan
from ..services.action_executor import execute_action, validate_action_plan

router = APIRouter(prefix="/api/actions", tags=["actions"], dependencies=[Depends(require_role(Role.user))])


@router.post("/execute")
@limiter.limit(rate_limits.write_endpoints)
async def execute(request: Request, plan: ChatActionPlan = Body(...)) -> dict:
    validated = validate_action_plan(plan)
    result = execute_action(validated)
    return {"plan": validated.model_dump(), "result": result}
