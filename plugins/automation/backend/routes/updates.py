"""Update management and offline help API (from app/api/updates.py)

Provides update checking, installation, rollback, and offline help search.
Supports version management and software update workflows.
"""
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request

from app.core.logging import get_security_logger
from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.update import (
    OfflineHelpSearchResult,
    RollbackRequest,
    RollbackResult,
    UpdateChannel,
    UpdateCheckResult,
    UpdateInstallRequest,
    UpdateInstallResult,
)
from app.services.offline_help import get_offline_help_entries, search_offline_help
from app.services.rollback_service import get_rollback_history
from app.services.update_checker import check_for_updates
from app.services.update_installer import install_update
from app.services.update_rollback import run as run_update_rollback

router = APIRouter(prefix="/api", tags=["updates"], dependencies=[Depends(require_role(Role.readonly))])
security_log = get_security_logger()


@router.get("/updates/check", response_model=UpdateCheckResult)
@limiter.limit(rate_limits.read_endpoints)
async def check_updates(
    request: Request,
    channel: str = Query(default=UpdateChannel.STABLE.value),
) -> UpdateCheckResult:
    """Check for available updates for one channel."""
    try:
        selected_channel = UpdateChannel(channel)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid update channel: {channel}") from exc
    security_log.info("updates_check_request", channel=selected_channel.value)
    try:
        return await check_for_updates(channel=selected_channel)
    except Exception as exc:  # pylint: disable=broad-except
        raise HTTPException(status_code=500, detail=f"Update check failed: {exc}") from exc


@router.post("/updates/install", response_model=UpdateInstallResult)
@limiter.limit(rate_limits.write_endpoints)
async def install_updates(
    request: Request,
    payload: UpdateInstallRequest = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> UpdateInstallResult:
    """Install update from given request."""
    security_log.info(
        "updates_install_request",
        channel=payload.channel.value,
        target_version=payload.target_version,
        dry_run=payload.dry_run,
    )
    try:
        return await install_update(payload)
    except Exception as exc:  # pylint: disable=broad-except
        raise HTTPException(status_code=500, detail=f"Update install failed: {exc}") from exc


@router.post("/updates/rollback", response_model=RollbackResult)
@limiter.limit(rate_limits.write_endpoints)
async def rollback_updates(
    request: Request,
    payload: RollbackRequest = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> RollbackResult:
    """Rollback update state to a target version."""
    security_log.info(
        "updates_rollback_request",
        target_version=payload.target_version,
        dry_run=payload.dry_run,
    )
    try:
        result = await run_update_rollback(payload)
        return RollbackResult.model_validate(result)
    except Exception as exc:  # pylint: disable=broad-except
        raise HTTPException(status_code=500, detail=f"Rollback failed: {exc}") from exc


@router.get("/updates/rollback-history")
@limiter.limit(rate_limits.read_endpoints)
async def rollback_history(
    request: Request,
    limit: int = Query(default=20, ge=1, le=200),
) -> dict:
    """Return rollback history entries."""
    items = get_rollback_history(limit=limit)
    security_log.info("rollback_history_request", total=len(items))
    return {"total": len(items), "items": [item.model_dump() for item in items]}


@router.get("/help/offline")
@limiter.limit(rate_limits.read_endpoints)
async def get_offline_help(request: Request) -> dict:
    """Return all offline help entries."""
    entries = get_offline_help_entries()
    security_log.info("offline_help_request", total=len(entries))
    return {"total": len(entries), "entries": [entry.model_dump() for entry in entries]}


@router.get("/help/search", response_model=OfflineHelpSearchResult)
@limiter.limit(rate_limits.read_endpoints)
async def search_help(
    request: Request,
    q: str = Query(default="", min_length=0, max_length=200),
) -> OfflineHelpSearchResult:
    """Search offline help entries."""
    security_log.info("offline_help_search_request", query=q)
    return search_offline_help(q)
