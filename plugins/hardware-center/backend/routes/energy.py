from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Query, Request

from app.core.limiting import limiter, rate_limits
from app.core.security import decode_token
from app.core.settings import settings
from app.models.auth import Role
from app.services.energy_monitor import collect_energy_metric, get_metrics, get_stats
from app.services.energy_notifications import alerts_for_anomalies, threshold_warnings
from app.services.energy_system import aggregate_energy_modules, run_integration_test
from app.services.predictive_maintenance import emit_warnings, predict_failures, train_model
from app.services.smart_home_bridge import discover_devices, get_overview, read_sensor_data, trigger_action
from app.services.thermal_logic import analyze_temperature, detect_overheating, emit_thermal_event

router = APIRouter(prefix="/api/energy", tags=["energy"])

_ROLE_RANK = {
    Role.readonly: 1,
    Role.user: 2,
    Role.admin: 3,
    Role.service: 4,
}


def _authorize(request: Request, required_role: Role) -> None:
    if settings.environment.lower() == "dev" or settings.auth_disabled:
        return
    auth = request.headers.get("authorization", "")
    token = ""
    if auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1].strip()
    else:
        token = str(request.cookies.get("bohub_access_token", "")).strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = decode_token(token)
    if _ROLE_RANK[user.role] < _ROLE_RANK[required_role]:
        raise HTTPException(status_code=403, detail="Insufficient role")


@router.post("/collect")
@limiter.limit(rate_limits.write_endpoints)
async def collect_metric(request: Request) -> dict:
    _authorize(request, Role.admin)
    result = collect_energy_metric()
    return {"metric": result["metric"].model_dump(), "event": result["event"].model_dump()}


@router.get("/metrics")
@limiter.limit(rate_limits.read_endpoints)
async def read_metrics(request: Request, hours: int = Query(default=24, ge=1, le=168)) -> dict:
    _authorize(request, Role.readonly)
    return {"hours": hours, "metrics": [item.model_dump() for item in get_metrics(hours=hours)]}


@router.get("/stats")
@limiter.limit(rate_limits.read_endpoints)
async def read_stats(request: Request, hours: int = Query(default=24, ge=1, le=168)) -> dict:
    _authorize(request, Role.readonly)
    return get_stats(hours=hours)


@router.get("/dashboard")
@limiter.limit(rate_limits.read_endpoints)
async def get_dashboard(request: Request) -> dict:
    _authorize(request, Role.readonly)
    return aggregate_energy_modules()


@router.get("/predictive")
@limiter.limit(rate_limits.read_endpoints)
async def predictive(request: Request) -> dict:
    _authorize(request, Role.readonly)
    predictions = predict_failures()
    return {
        "model_state": train_model(),
        "predictions": [item.model_dump() for item in predictions],
        "warnings": emit_warnings(predictions),
    }


@router.get("/smart-home/devices")
@limiter.limit(rate_limits.read_endpoints)
async def smart_home_devices(request: Request) -> dict:
    _authorize(request, Role.readonly)
    return {"devices": [item.model_dump() for item in discover_devices()], "overview": get_overview()}


@router.get("/smart-home/sensor/{device_id}")
@limiter.limit(rate_limits.read_endpoints)
async def smart_home_sensor(request: Request, device_id: str) -> dict:
    _authorize(request, Role.readonly)
    try:
        return read_sensor_data(device_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/smart-home/action")
@limiter.limit(rate_limits.write_endpoints)
async def smart_home_action(request: Request, topic: str, state: str = "on") -> dict:
    _authorize(request, Role.admin)
    try:
        return trigger_action(topic, {"state": state})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/thermal/analyze")
@limiter.limit(rate_limits.read_endpoints)
async def thermal_analyze(request: Request, readings: list[float]) -> dict:
    _authorize(request, Role.readonly)
    analysis = analyze_temperature(readings)
    overheating = detect_overheating(readings)
    latest = readings[-1] if readings else 0.0
    event = emit_thermal_event("sensor-main", latest)
    return {"analysis": analysis, "overheating": overheating, "event": event.model_dump()}


@router.get("/notifications")
@limiter.limit(rate_limits.read_endpoints)
async def energy_notifications(request: Request) -> dict:
    _authorize(request, Role.readonly)
    metrics = get_metrics(hours=24)
    latest_power = metrics[-1].power_watts if metrics else 0.0
    alerts = threshold_warnings(latest_power) + alerts_for_anomalies(metrics)
    return {"count": len(alerts), "alerts": [item.model_dump() for item in alerts]}


@router.get("/integration")
@limiter.limit(rate_limits.read_endpoints)
async def integration(request: Request) -> dict:
    _authorize(request, Role.readonly)
    return run_integration_test()


@router.get("/awattar")
@limiter.limit(rate_limits.read_endpoints)
async def awattar_marketdata(request: Request) -> dict:
    """Proxy aWATTar marketdata to avoid browser CORS issues."""
    _authorize(request, Role.readonly)
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.get("https://api.awattar.de/v1/marketdata")
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"aWATTar request failed: {exc}") from exc

    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"aWATTar request failed (HTTP {response.status_code})")

    return response.json() if response.content else {}
