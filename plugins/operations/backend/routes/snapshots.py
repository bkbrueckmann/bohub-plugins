"""Snapshot management endpoints (from app/api/snapshots.py)

Provides system snapshot functionality for change tracking and rollback operations.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.snapshot_context import SnapshotContext
from app.services.snapshot_engine import SnapshotEngine

router = APIRouter(
    prefix="/api/snapshots",
    tags=["snapshots"],
    dependencies=[Depends(require_role(Role.readonly))],
)


@router.get("/list", response_model=List[dict])
@limiter.limit(rate_limits.read_endpoints)
async def list_snapshots(request: Request):
    """List all snapshots."""
    snaps = await SnapshotEngine.list_snapshots()
    return [
        {
            "id": s.id,
            "timestamp": s.timestamp,
            "action_type": s.action_type,
            "target": s.target,
        }
        for s in snaps
    ]


@router.post("/rollback/{snapshot_id}")
@limiter.limit(rate_limits.write_endpoints)
async def rollback(
    request: Request,
    snapshot_id: int,
    _user=Depends(require_role(Role.admin)),
):
    """Rollback to a specific snapshot."""
    async with SnapshotContext(action_type="rollback_request", target=f"snapshot:{snapshot_id}") as ctx:
        ctx.before = {"snapshot_id": snapshot_id}
        ok = await SnapshotEngine.rollback(snapshot_id)
        ctx.after = {"snapshot_id": snapshot_id, "rollback_ok": bool(ok)}
    if not ok:
        raise HTTPException(status_code=404, detail="Snapshot nicht gefunden oder Rollback nicht möglich")
    return {"status": "rollback ok"}


@router.post("/context-probe")
@limiter.limit(rate_limits.write_endpoints)
async def context_probe(
    request: Request,
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Debug endpoint to probe snapshot context."""
    async with SnapshotContext(action_type="context_probe", target="snapshot_context") as ctx:
        ctx.before = {"probe": "start"}
        ctx.after = {"probe": "done"}
    return {"status": "ok", "snapshot_id": ctx.id}
