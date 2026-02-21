"""API router for autopilot rule engine and approvals."""

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request

from app.core.logging import get_security_logger
from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.autopilot import (
    ApprovalDecisionResult,
    AutopilotRule,
    AutopilotRuleCreate,
    AutopilotRuleUpdate,
    AutopilotSimulationRequest,
    AutopilotSimulationResult,
)
from ..services.approval_service import list_pending_actions
from app.services.event_core import approve_pending_action, get_recent_events, simulate_event
from ..services.rule_engine import create_rule, delete_rule, list_rules, update_rule

router = APIRouter(
    prefix="/api/autopilot",
    tags=["autopilot"],
    dependencies=[Depends(require_role(Role.readonly))],
)
security_log = get_security_logger()


@router.get("/rules", response_model=list[AutopilotRule])
@limiter.limit(rate_limits.read_endpoints)
async def get_rules(request: Request) -> list[AutopilotRule]:
    """Return configured autopilot rules."""
    rules = list_rules()
    security_log.info("autopilot_rules_listed", count=len(rules))
    return rules


@router.post("/rules", response_model=AutopilotRule)
@limiter.limit(rate_limits.write_endpoints)
async def add_rule(
    request: Request,
    payload: AutopilotRuleCreate = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> AutopilotRule:
    """Create one autopilot rule."""
    rule = create_rule(payload)
    security_log.info("autopilot_rule_created", rule_id=rule.id, name=rule.name)
    return rule


@router.put("/rules/{rule_id}", response_model=AutopilotRule)
@limiter.limit(rate_limits.write_endpoints)
async def edit_rule(
    request: Request,
    rule_id: str,
    payload: AutopilotRuleUpdate = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> AutopilotRule:
    """Update one autopilot rule."""
    updated = update_rule(rule_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Rule not found")
    security_log.info("autopilot_rule_updated", rule_id=updated.id)
    return updated


@router.delete("/rules/{rule_id}")
@limiter.limit(rate_limits.write_endpoints)
async def remove_rule(
    request: Request,
    rule_id: str,
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Delete one autopilot rule."""
    deleted = delete_rule(rule_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Rule not found")
    security_log.info("autopilot_rule_deleted", rule_id=rule_id)
    return {"deleted": True}


@router.get("/events")
@limiter.limit(rate_limits.read_endpoints)
async def get_events(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    event_type: str | None = Query(default=None),
) -> dict:
    """Return recent autopilot events."""
    events = get_recent_events(limit=limit, event_type=event_type)
    return {"total": len(events), "events": [event.model_dump() for event in events]}


@router.post("/simulate", response_model=AutopilotSimulationResult)
@limiter.limit(rate_limits.write_endpoints)
async def run_simulation(
    request: Request,
    payload: AutopilotSimulationRequest = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> AutopilotSimulationResult:
    """Dry-run one synthetic event against current rule set."""
    security_log.info("autopilot_simulation_requested", event_type=payload.event_type)
    return await simulate_event(payload)


@router.get("/pending-approvals")
@limiter.limit(rate_limits.read_endpoints)
async def get_pending_approvals(request: Request) -> dict:
    """Return all pending approval actions."""
    pending = list_pending_actions()
    return {"total": len(pending), "actions": [action.model_dump() for action in pending]}


@router.post("/approve/{action_id}", response_model=ApprovalDecisionResult)
@limiter.limit(rate_limits.write_endpoints)
async def approve_action(
    request: Request,
    action_id: str,
    _user=Depends(require_role(Role.admin)),
) -> ApprovalDecisionResult:
    """Approve and execute one pending action."""
    result = await approve_pending_action(action_id)
    if not result.action and not result.approved:
        raise HTTPException(status_code=404, detail=result.message)
    return result
