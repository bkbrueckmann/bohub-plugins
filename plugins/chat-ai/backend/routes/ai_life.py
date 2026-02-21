from __future__ import annotations

from fastapi import APIRouter, Depends

from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.ai_life_system import ai_life_integration_snapshot
from app.services.behavior_predictor import behavior_prediction
from app.services.decision_support import decision_support
from app.services.life_dashboard import life_dashboard
from app.services.life_data_ai import life_data_aggregation
from app.services.longterm_planner import long_term_planning
from app.services.opportunity_ai import opportunity_detection
from app.services.recommendation_engine import recommendation_engine
from app.services.risk_assessment import risk_assessment
from app.services.scenario_simulator import scenario_simulation

router = APIRouter(
    prefix="/api/ai-life",
    tags=["ai-life"],
    dependencies=[Depends(require_role(Role.readonly))],
)


@router.get("/aggregation")
async def aggregation() -> dict:
    return life_data_aggregation()


@router.get("/behavior")
async def behavior() -> dict:
    return behavior_prediction()


@router.get("/decision-support")
async def support() -> dict:
    return decision_support()


@router.get("/scenarios")
async def scenarios() -> dict:
    return scenario_simulation()


@router.get("/risk")
async def risk() -> dict:
    return risk_assessment()


@router.get("/opportunities")
async def opportunities() -> dict:
    return opportunity_detection()


@router.get("/longterm-plan")
async def longterm_plan() -> dict:
    return long_term_planning()


@router.get("/dashboard")
async def dashboard() -> dict:
    return life_dashboard()


@router.get("/recommendations")
async def recommendations() -> dict:
    return recommendation_engine()


@router.get("/integration")
async def integration() -> dict:
    return ai_life_integration_snapshot()


@router.get("/wiring-check")
async def wiring_check() -> dict:
    aggregation = life_data_aggregation()
    behavior = behavior_prediction()
    support = decision_support()
    scenarios = scenario_simulation()
    risk = risk_assessment()
    opportunities = opportunity_detection()
    planning = long_term_planning()
    dashboard = life_dashboard()
    recommendations = recommendation_engine()
    return {
        "status": "ok",
        "modules": {
            "life_data_ai": bool(aggregation),
            "behavior_predictor": bool(behavior),
            "decision_support": bool(support),
            "scenario_simulator": bool(scenarios),
            "risk_assessment": bool(risk),
            "opportunity_ai": bool(opportunities),
            "longterm_planner": bool(planning),
            "life_dashboard": bool(dashboard),
            "recommendation_engine": bool(recommendations),
        },
        "snapshot": {
            "aggregation": aggregation,
            "behavior": behavior,
            "decision_support": support,
            "scenarios": scenarios,
            "risk": risk,
            "opportunities": opportunities,
            "longterm_plan": planning,
            "dashboard": dashboard,
            "recommendations": recommendations,
        },
    }
