from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.logging import get_security_logger
from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.database import AsyncSessionLocal
from app.services.health_widgets import (
    adjust_water_glasses,
    get_dwd_warnings,
    get_recalls,
    get_widget_state,
    set_meal_plan,
    set_medication_status,
)

router = APIRouter()
security_log = get_security_logger()


class WaterDeltaPayload(BaseModel):
    delta: int = Field(default=0, ge=-20, le=20)


class MealPlanPayload(BaseModel):
    meal_plan: str = Field(default="", max_length=1000)


class MedicationPayload(BaseModel):
    taken: bool


async def _ensure_snapshots_table() -> bool:
    """Create snapshots table on demand when legacy DB is missing it."""
    create_stmt = """
    CREATE TABLE IF NOT EXISTS snapshots (
        id INTEGER PRIMARY KEY,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
        action_type VARCHAR(64) NOT NULL,
        target VARCHAR(256) NOT NULL,
        before_state TEXT,
        after_state TEXT
    )
    """
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text(create_stmt))
            await session.commit()
        return True
    except SQLAlchemyError:
        return False


async def _read_health() -> dict:
    db_status = "ok"
    snapshots_status = "ok"
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db_status = "error"

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1 FROM snapshots LIMIT 1"))
    except SQLAlchemyError as exc:
        message = str(exc).lower()
        missing_table = (
            "no such table" in message
            or "does not exist" in message
            or "undefined table" in message
        )
        if missing_table and await _ensure_snapshots_table():
            try:
                async with AsyncSessionLocal() as session:
                    await session.execute(text("SELECT 1 FROM snapshots LIMIT 1"))
            except SQLAlchemyError:
                snapshots_status = "error"
        else:
            snapshots_status = "error"

    return {"status": "ok", "database": db_status, "snapshots": snapshots_status}


@router.get("/health", tags=["health"])
@limiter.limit(rate_limits.read_endpoints)
async def health(request: Request) -> dict:
    security_log.info("health_check", endpoint="/health")
    return await _read_health()


@router.get("/api/health", tags=["health"])
@limiter.limit(rate_limits.read_endpoints)
async def api_health(
    request: Request,
    _user=Depends(require_role(Role.readonly)),
) -> dict:
    security_log.info("health_check", endpoint="/api/health")
    return await _read_health()


@router.get("/api/health/widgets/state", tags=["health"])
@limiter.limit(rate_limits.read_endpoints)
async def health_widgets_state(request: Request) -> dict:
    return get_widget_state()


@router.post("/api/health/widgets/water", tags=["health"])
@limiter.limit(rate_limits.write_endpoints)
async def health_widgets_water(request: Request, payload: WaterDeltaPayload) -> dict:
    return adjust_water_glasses(payload.delta)


@router.post("/api/health/widgets/meal", tags=["health"])
@limiter.limit(rate_limits.write_endpoints)
async def health_widgets_meal(request: Request, payload: MealPlanPayload) -> dict:
    return set_meal_plan(payload.meal_plan)


@router.post("/api/health/widgets/medications/{index}", tags=["health"])
@limiter.limit(rate_limits.write_endpoints)
async def health_widgets_medications(request: Request, index: int, payload: MedicationPayload) -> dict:
    try:
        return set_medication_status(index=index, taken=payload.taken)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/health/widgets/recalls", tags=["health"])
@limiter.limit(rate_limits.read_endpoints)
async def health_widgets_recalls(request: Request, limit: int = 5) -> dict:
    limit = max(1, min(10, int(limit)))
    return get_recalls(limit=limit)


@router.get("/api/health/widgets/dwd-warnings", tags=["health"])
@limiter.limit(rate_limits.read_endpoints)
async def health_widgets_dwd_warnings(request: Request) -> dict:
    return get_dwd_warnings()
