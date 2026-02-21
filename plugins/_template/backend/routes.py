"""Routes for the my-plugin plugin.

Replace 'my-plugin' with your actual plugin ID and adapt endpoints as needed.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.middleware.auth import require_role
from app.models.auth import Role

router = APIRouter(prefix="/api/my-plugin", tags=["my-plugin"])


@router.get("/status", dependencies=[Depends(require_role(Role.readonly))])
async def get_status() -> dict:
    """Return plugin status – replace with your actual logic."""
    return {"status": "ok", "plugin": "my-plugin"}
