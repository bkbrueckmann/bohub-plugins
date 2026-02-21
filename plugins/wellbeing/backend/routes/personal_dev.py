from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.achievements import achievement_timeline
from app.services.distraction_ai import add_distraction_event, distraction_snapshot
from app.services.focus_tracker import add_focus_session, focus_snapshot
from app.services.goal_tracker import add_goal, goal_tracking_snapshot, list_goals, update_goal_progress
from app.services.life_strategy_ai import life_strategy_simulation
from app.services.motivation_ai import motivation_analysis
from app.services.personal_dev_system import personal_dev_integration_snapshot, reset_personal_dev_state
from app.services.personal_insights import personal_insights_snapshot
from app.services.productivity_ai import productivity_prediction
from app.services.time_allocation import add_time_entry, time_allocation_snapshot

router = APIRouter(
    prefix="/api/personal-dev",
    tags=["personal-development"],
    dependencies=[Depends(require_role(Role.readonly))],
)


class GoalCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    category: str = "general"
    target_value: float = Field(default=1.0, gt=0.0, le=1000000.0)
    current_value: float = Field(default=0.0, ge=0.0, le=1000000.0)
    due_date: datetime | None = None


class GoalProgressRequest(BaseModel):
    current_value: float = Field(ge=0.0, le=1000000.0)


class TimeEntryRequest(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    duration_min: int = Field(ge=1, le=1440)
    timestamp: datetime | None = None


class FocusSessionRequest(BaseModel):
    duration_min: int = Field(ge=1, le=1440)
    quality: int = Field(default=3, ge=1, le=5)
    timestamp: datetime | None = None


class DistractionRequest(BaseModel):
    kind: str = Field(min_length=1, max_length=80)
    severity: int = Field(default=2, ge=1, le=5)
    timestamp: datetime | None = None


@router.post("/goals", dependencies=[Depends(require_role(Role.user))])
async def goals_add(payload: GoalCreateRequest) -> dict:
    return add_goal(
        title=payload.title,
        category=payload.category,
        target_value=payload.target_value,
        current_value=payload.current_value,
        due_date=payload.due_date,
    )


@router.get("/goals")
async def goals() -> dict:
    goals = list_goals(limit=300)
    return {"count": len(goals), "goals": goals, "summary": goal_tracking_snapshot()}


@router.patch("/goals/{goal_id}/progress", dependencies=[Depends(require_role(Role.user))])
async def goals_progress(goal_id: str, payload: GoalProgressRequest) -> dict:
    updated = update_goal_progress(goal_id, payload.current_value)
    if not updated:
        raise HTTPException(status_code=404, detail="Goal not found")
    return updated


@router.post("/time", dependencies=[Depends(require_role(Role.user))])
async def time_add(payload: TimeEntryRequest) -> dict:
    return add_time_entry(category=payload.category, duration_min=payload.duration_min, timestamp=payload.timestamp)


@router.get("/time")
async def time_summary() -> dict:
    return time_allocation_snapshot()


@router.post("/focus", dependencies=[Depends(require_role(Role.user))])
async def focus_add(payload: FocusSessionRequest) -> dict:
    return add_focus_session(
        duration_min=payload.duration_min,
        quality=payload.quality,
        timestamp=payload.timestamp,
    )


@router.get("/focus")
async def focus_data() -> dict:
    return focus_snapshot()


@router.post("/distractions", dependencies=[Depends(require_role(Role.user))])
async def distractions_add(payload: DistractionRequest) -> dict:
    return add_distraction_event(kind=payload.kind, severity=payload.severity, timestamp=payload.timestamp)


@router.get("/distractions")
async def distractions_data() -> dict:
    return distraction_snapshot()


@router.get("/motivation")
async def motivation() -> dict:
    return motivation_analysis()


@router.get("/productivity")
async def productivity() -> dict:
    return productivity_prediction()


@router.get("/achievements")
async def achievements() -> dict:
    return achievement_timeline()


@router.get("/insights")
async def insights() -> dict:
    return personal_insights_snapshot()


@router.get("/strategy")
async def strategy() -> dict:
    return life_strategy_simulation()


@router.get("/integration")
async def integration() -> dict:
    return personal_dev_integration_snapshot()


@router.post("/reset", dependencies=[Depends(require_role(Role.admin))])
async def reset() -> dict:
    reset_personal_dev_state()
    return {"status": "ok"}
