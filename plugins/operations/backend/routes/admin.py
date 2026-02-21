"""Admin audit log endpoints (from app/api/admin.py)

Provides administrative audit trail access for system monitoring and compliance.
These endpoints support security auditing and activity tracking.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.audit_service import count_audit_events, list_audit_events

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))])


@router.get("/audit-logs")
@limiter.limit(rate_limits.read_endpoints)
async def audit_logs(
    request: Request,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=100000),
) -> dict:
    """List audit events with pagination."""
    items = list_audit_events(limit=limit, offset=offset)
    total = count_audit_events()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": items,
    }
