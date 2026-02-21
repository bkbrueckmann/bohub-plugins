"""In-app bell notifications API (from app/api/notifications.py)

Provides notification management endpoints with read status tracking.
Supports notification summary, listing, creation, and deletion.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.core.limiting import limiter, rate_limits
from app.database import get_session
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.notification import NotificationCreate, NotificationResponse, NotificationSummary
from app.services.bell_service import (
    create_notification,
    delete_notification,
    get_summary,
    list_notifications,
    mark_all_read,
    mark_read,
)
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("/summary", response_model=NotificationSummary)
@limiter.limit(rate_limits.read_endpoints)
async def notifications_summary(
    request: Request,
    db: AsyncSession = Depends(get_session),
    _user=Depends(require_role(Role.readonly)),
) -> NotificationSummary:
    """Unread count + severity flags – polled by the NotificationBell (30s)."""
    return await get_summary(db)


@router.get("", response_model=list[NotificationResponse])
@limiter.limit(rate_limits.read_endpoints)
async def list_notifications_endpoint(
    request: Request,
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_session),
    _user=Depends(require_role(Role.readonly)),
) -> list[NotificationResponse]:
    """List notifications with optional filtering."""
    return await list_notifications(db, unread_only=unread_only, limit=limit)


@router.post("", response_model=NotificationResponse, status_code=201)
@limiter.limit(rate_limits.write_endpoints)
async def create_notification_endpoint(
    request: Request,
    payload: NotificationCreate,
    db: AsyncSession = Depends(get_session),
    _user=Depends(require_role(Role.admin)),
) -> NotificationResponse:
    """Create a new notification."""
    return await create_notification(db, payload)


@router.post("/{notification_id}/read")
@limiter.limit(rate_limits.write_endpoints)
async def mark_notification_read(
    request: Request,
    notification_id: int,
    db: AsyncSession = Depends(get_session),
    _user=Depends(require_role(Role.readonly)),
) -> dict:
    """Mark a specific notification as read."""
    ok = await mark_read(db, notification_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"ok": True}


@router.post("/read-all")
@limiter.limit(rate_limits.write_endpoints)
async def mark_all_notifications_read(
    request: Request,
    db: AsyncSession = Depends(get_session),
    _user=Depends(require_role(Role.readonly)),
) -> dict:
    """Mark all notifications as read."""
    count = await mark_all_read(db)
    return {"marked_read": count}


@router.delete("/{notification_id}")
@limiter.limit(rate_limits.write_endpoints)
async def delete_notification_endpoint(
    request: Request,
    notification_id: int,
    db: AsyncSession = Depends(get_session),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Delete a notification."""
    ok = await delete_notification(db, notification_id)
    if not ok:
        raise HTTPException(
            status_code=404,
            detail="Notification not found or is a core notification (non-deletable)",
        )
    return {"ok": True}
