"""Approval queue and safety rails for autopilot actions."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta

from app.models.autopilot import AutopilotAction

MAX_ACTIONS_PER_HOUR = 10
_pending_actions: dict[str, AutopilotAction] = {}
_executed_timestamps: deque[datetime] = deque()


def reset_state() -> None:
    """Reset all in-memory approval and safety state."""
    _pending_actions.clear()
    _executed_timestamps.clear()


def add_pending_action(action: AutopilotAction) -> None:
    """Store an action that requires approval."""
    _pending_actions[action.id] = action


def list_pending_actions() -> list[AutopilotAction]:
    """Return all actions waiting for approval."""
    return sorted(_pending_actions.values(), key=lambda item: item.created_at)


def pop_pending_action(action_id: str) -> AutopilotAction | None:
    """Take one action out of the pending queue."""
    return _pending_actions.pop(action_id, None)


def _prune_executed(now: datetime) -> None:
    cutoff = now - timedelta(hours=1)
    while _executed_timestamps and _executed_timestamps[0] < cutoff:
        _executed_timestamps.popleft()


def can_execute_action(now: datetime | None = None) -> bool:
    """Check max actions/hour safety rail."""
    current = now or datetime.utcnow()
    _prune_executed(current)
    return len(_executed_timestamps) < MAX_ACTIONS_PER_HOUR


def record_execution(now: datetime | None = None) -> None:
    """Record one successful action execution timestamp."""
    _executed_timestamps.append(now or datetime.utcnow())
