"""Event management and streaming API (from app/api/events.py)

Provides event emission, history, and Server-Sent Events streaming.
Supports real-time event monitoring and autopilot action triggering.
"""
import asyncio
import json
from typing import Any

from fastapi import APIRouter, Body, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.event_core import emit_event, get_recent_events
from app.services.event_bus import subscribe, unsubscribe

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("/recent")
@limiter.limit(rate_limits.read_endpoints)
async def recent(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    event_type: str | None = Query(default=None),
    _user=Depends(require_role(Role.readonly)),
) -> dict:
    """Get recent events with optional type filter."""
    events = get_recent_events(limit=limit, event_type=event_type)
    return {"total": len(events), "events": [event.model_dump() for event in events]}


@router.post("/emit")
@limiter.limit(rate_limits.write_endpoints)
async def emit(
    request: Request,
    event_type: str = Body(..., embed=True),
    message: str = Body(..., embed=True),
    severity: str = Body("info", embed=True),
    source: str = Body("api", embed=True),
    payload: dict[str, Any] = Body(default_factory=dict, embed=True),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Emit a new event and trigger matching autopilot rules."""
    event, actions = await emit_event(
        event_type=event_type,
        message=message,
        severity=severity,
        source=source,
        payload=payload,
    )
    return {"event": event.model_dump(), "actions": [action.model_dump() for action in actions]}


@router.get("/stream")
async def stream(
    request: Request,
    event_type: str = Query(default="*"),
    limit: int = Query(default=25, ge=1, le=200),
) -> StreamingResponse:
    """Stream events via Server-Sent Events (SSE)."""
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=200)

    async def _enqueue(payload: dict[str, Any]) -> None:
        try:
            queue.put_nowait(json.dumps(payload, ensure_ascii=True))
        except asyncio.QueueFull:
            try:
                _ = queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            queue.put_nowait(json.dumps(payload, ensure_ascii=True))

    async def _handler(event) -> None:
        await _enqueue(event.model_dump(mode="json"))

    subscribe(event_type, _handler)

    for event in get_recent_events(limit=limit, event_type=None if event_type == "*" else event_type):
        await _enqueue(event.model_dump(mode="json"))

    async def generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=20.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield f"data: {payload}\n\n"
        finally:
            unsubscribe(event_type, _handler)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
