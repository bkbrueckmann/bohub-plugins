"""System status, maintenance and lockdown endpoints (from app/api/system_status.py)

Provides runtime status monitoring, maintenance windows, and emergency lockdown management.
These endpoints support system administration and operational monitoring.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.audit_service import append_audit_event
from app.services.expiring_items import get_expiring_items, refresh_expiring_items
from app.services.lockdown import disable as lockdown_disable
from app.services.lockdown import enable as lockdown_enable
from app.services.lockdown import status as lockdown_status
from app.services.maintenance_windows import add_window, get_window_status, list_windows, remove_window
from app.services.system_status import get_system_status

router = APIRouter(prefix="/api", tags=["runtime-status"])


@router.get("/system-status")
@limiter.limit(rate_limits.read_endpoints)
async def system_status(request: Request) -> dict:
    """Get current system status and health metrics."""
    return get_system_status()


@router.get("/maintenance-status")
@limiter.limit(rate_limits.read_endpoints)
async def maintenance_status(request: Request) -> dict:
    """Get maintenance status and list of active maintenance windows."""
    status_payload = get_window_status()
    status_payload["windows"] = list_windows()
    return status_payload


@router.post("/maintenance-status/windows")
@limiter.limit(rate_limits.write_endpoints)
async def maintenance_add_window(
    request: Request,
    name: str = Body(..., embed=True),
    start_at: str = Body(..., embed=True),
    end_at: str = Body(..., embed=True),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Add a new maintenance window."""
    try:
        start = datetime.fromisoformat(str(start_at).replace("Z", "+00:00"))
        end = datetime.fromisoformat(str(end_at).replace("Z", "+00:00"))
        item = add_window(name=name, start_at=start, end_at=end)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    append_audit_event(
        event="maintenance_window_added",
        level="warning",
        details={"id": item.get("id"), "name": item.get("name")},
        actor="admin",
        source="maintenance",
    )
    return {"ok": True, "window": item, "status": get_window_status()}


@router.delete("/maintenance-status/windows/{window_id}")
@limiter.limit(rate_limits.write_endpoints)
async def maintenance_delete_window(
    request: Request,
    window_id: str,
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Remove a maintenance window by ID."""
    deleted = remove_window(window_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Window not found")
    append_audit_event(
        event="maintenance_window_removed",
        level="warning",
        details={"id": window_id},
        actor="admin",
        source="maintenance",
    )
    return {"ok": True, "window_id": window_id, "status": get_window_status()}


@router.get("/lockdown-status")
@limiter.limit(rate_limits.read_endpoints)
async def get_lockdown_status(request: Request) -> dict:
    """Get current lockdown status."""
    return lockdown_status()


@router.post("/lockdown/enable")
@limiter.limit(rate_limits.write_endpoints)
async def enable_lockdown(
    request: Request,
    reason: str = Body(default="manual", embed=True),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Enable emergency lockdown mode."""
    state = lockdown_enable(reason)
    append_audit_event(
        event="lockdown_enabled",
        level="critical",
        details={"reason": state.get("reason")},
        actor="admin",
        source="lockdown",
    )
    return state


@router.post("/lockdown/disable")
@limiter.limit(rate_limits.write_endpoints)
async def disable_lockdown(
    request: Request,
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Disable emergency lockdown mode."""
    state = lockdown_disable()
    append_audit_event(
        event="lockdown_disabled",
        level="warning",
        details={},
        actor="admin",
        source="lockdown",
    )
    return state


@router.get("/expiring-items")
@limiter.limit(rate_limits.read_endpoints)
async def expiring_items(
    request: Request,
    limit: int = Query(default=10, ge=1, le=200),
) -> dict:
    """Get list of items expiring soon (documents, licenses, etc.)."""
    payload = get_expiring_items(max_items=limit)
    payload["limit"] = limit
    return payload


@router.post("/expiring-items/refresh")
@limiter.limit(rate_limits.write_endpoints)
async def refresh_expiring(
    request: Request,
    limit: int = Body(default=25, embed=True),
    lookahead_days: int = Body(default=365, embed=True),
    reminder_days: int = Body(default=30, embed=True),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Refresh expiring items cache with custom parameters."""
    payload = refresh_expiring_items(
        max_items=limit,
        lookahead_days=lookahead_days,
        reminder_days=reminder_days,
    )
    append_audit_event(
        event="expiring_items_refreshed",
        level="info",
        details={"total": payload.get("total", 0)},
        actor="admin",
        source="expiry",
    )
    return payload
