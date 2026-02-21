from __future__ import annotations

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel, Field

from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.coaching_ai import autonomous_coaching
from app.services.decision_executor import autonomous_decision_executor
from app.services.emotion_ai import emotional_trend_analyzer, log_emotion
from app.services.future_scenarios import future_scenario_generator
from app.services.goal_adjustment_ai import autonomous_goal_adjustment
from app.services.growth_simulator import personal_growth_simulator
from app.services.life_intelligence_core import reset_advanced_ai_state, unified_life_intelligence_core
from app.services.life_satisfaction_ai import life_satisfaction_predictor
from app.services.relationship_ai import relationship_insight_engine
from app.services.self_evolution_ai import self_evolution_engine

router = APIRouter(
    prefix="/api/advanced-ai",
    tags=["advanced-ai"],
    dependencies=[Depends(require_role(Role.readonly))],
)


class EmotionLogRequest(BaseModel):
    score: float = Field(ge=-1.0, le=1.0)
    note: str = Field(default="", max_length=500)


class DecisionRequest(BaseModel):
    action: str = Field(min_length=1, max_length=200)
    approvals: int = Field(default=0, ge=0, le=10)


class SelfEvolutionRequest(BaseModel):
    proposed_version: str = Field(min_length=1, max_length=120)
    metric_delta: float = Field(ge=-1.0, le=1.0)


@router.get("/goal-adjustment")
async def goal_adjustment() -> dict:
    return autonomous_goal_adjustment()


@router.post("/emotion/log", dependencies=[Depends(require_role(Role.user))])
async def emotion_log(payload: EmotionLogRequest) -> dict:
    return log_emotion(score=payload.score, note=payload.note)


@router.get("/emotion-trend")
async def emotion_trend() -> dict:
    return emotional_trend_analyzer()


@router.get("/relationship-insights")
async def relationship_insights(third_party_consent: bool = False) -> dict:
    return relationship_insight_engine(third_party_consent=third_party_consent)


@router.get("/growth-simulation")
async def growth_simulation() -> dict:
    return personal_growth_simulator()


@router.get("/life-satisfaction")
async def life_satisfaction() -> dict:
    return life_satisfaction_predictor()


@router.get("/coaching")
async def coaching() -> dict:
    return autonomous_coaching()


@router.get("/future-scenarios")
async def future_scenarios() -> dict:
    return future_scenario_generator()


@router.post("/decision-executor", dependencies=[Depends(require_role(Role.user))])
async def decision_executor(payload: DecisionRequest) -> dict:
    return autonomous_decision_executor(action=payload.action, approvals=payload.approvals)


@router.post("/self-evolution", dependencies=[Depends(require_role(Role.admin))])
async def self_evolution(payload: SelfEvolutionRequest) -> dict:
    return self_evolution_engine(
        proposed_version=payload.proposed_version,
        metric_delta=payload.metric_delta,
    )


@router.get("/integration")
async def integration() -> dict:
    return unified_life_intelligence_core()


@router.post("/reset", dependencies=[Depends(require_role(Role.admin))])
async def reset() -> dict:
    reset_advanced_ai_state()
    return {"status": "ok"}
