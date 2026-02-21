from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.habit_tracker import add_habit_event, habit_summary, list_habit_events
from app.services.health_risk_ai import predict_health_risk
from app.services.life_balance_ai import optimize_life_balance
from app.services.mental_load_ai import detect_mental_load
from app.services.nutrition_analyzer import add_meal_entry, analyze_nutrition
from app.services.routine_optimizer import optimize_routine
from app.services.sleep_analyzer import analyze_sleep_patterns, track_sleep
from app.services.fitness_tracker import add_workout_entry, fitness_progress
from app.services.wellbeing import get_wellbeing_dashboard
from app.services.wellbeing_system import reset_wellbeing_state, wellbeing_integration_snapshot

router = APIRouter(
    prefix="/api/wellbeing",
    tags=["wellbeing"],
    dependencies=[Depends(require_role(Role.readonly))],
)


class HabitEventRequest(BaseModel):
    habit: str = Field(min_length=1, max_length=120)
    status: str = "done"
    timestamp: datetime | None = None


class SleepSessionRequest(BaseModel):
    start_time: datetime
    end_time: datetime
    quality: int = Field(default=3, ge=1, le=5)


class MealEntryRequest(BaseModel):
    meal_name: str = Field(min_length=1, max_length=120)
    calories_kcal: float = Field(ge=0.0, le=15000.0)
    protein_g: float = Field(default=0.0, ge=0.0, le=1000.0)
    carbs_g: float = Field(default=0.0, ge=0.0, le=1000.0)
    fat_g: float = Field(default=0.0, ge=0.0, le=1000.0)
    timestamp: datetime | None = None


class WorkoutEntryRequest(BaseModel):
    activity: str = Field(min_length=1, max_length=120)
    duration_min: int = Field(ge=1, le=1440)
    calories_burned: float = Field(default=0.0, ge=0.0, le=10000.0)
    timestamp: datetime | None = None


@router.post("/habits", dependencies=[Depends(require_role(Role.user))])
async def habits_add(payload: HabitEventRequest) -> dict:
    return add_habit_event(habit=payload.habit, status=payload.status, timestamp=payload.timestamp)


@router.get("/habits")
async def habits_list(limit: int = 100) -> dict:
    events = list_habit_events(limit=limit)
    return {"count": len(events), "events": events, "summary": habit_summary()}


@router.post("/sleep", dependencies=[Depends(require_role(Role.user))])
async def sleep_add(payload: SleepSessionRequest) -> dict:
    return track_sleep(payload.start_time, payload.end_time, payload.quality)


@router.get("/sleep")
async def sleep_summary() -> dict:
    return analyze_sleep_patterns()


@router.post("/nutrition", dependencies=[Depends(require_role(Role.user))])
async def nutrition_add(payload: MealEntryRequest) -> dict:
    return add_meal_entry(
        meal_name=payload.meal_name,
        calories_kcal=payload.calories_kcal,
        protein_g=payload.protein_g,
        carbs_g=payload.carbs_g,
        fat_g=payload.fat_g,
        timestamp=payload.timestamp,
    )


@router.get("/nutrition")
async def nutrition_summary() -> dict:
    return analyze_nutrition()


@router.post("/fitness", dependencies=[Depends(require_role(Role.user))])
async def fitness_add(payload: WorkoutEntryRequest) -> dict:
    return add_workout_entry(
        activity=payload.activity,
        duration_min=payload.duration_min,
        calories_burned=payload.calories_burned,
        timestamp=payload.timestamp,
    )


@router.get("/fitness")
async def fitness_summary() -> dict:
    return fitness_progress()


@router.get("/routine")
async def routine() -> dict:
    return optimize_routine()


@router.get("/risk")
async def risk() -> dict:
    return predict_health_risk()


@router.get("/mental-load")
async def mental_load() -> dict:
    return detect_mental_load()


@router.get("/life-balance")
async def life_balance() -> dict:
    return optimize_life_balance()


@router.get("/dashboard")
async def dashboard() -> dict:
    return get_wellbeing_dashboard()


@router.get("/integration")
async def integration() -> dict:
    return wellbeing_integration_snapshot()


@router.post("/reset", dependencies=[Depends(require_role(Role.admin))])
async def reset() -> dict:
    reset_wellbeing_state()
    return {"status": "ok"}
