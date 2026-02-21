"""Action registry for autopilot rule execution."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.core.logging import get_security_logger

ActionHandler = Callable[[dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]
ACTION_REGISTRY: dict[str, ActionHandler] = {}
security_log = get_security_logger()


async def _noop_action(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    return {"success": True, "message": "Noop action executed", "params": params, "context": context}


async def _send_alert_action(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    security_log.info(
        "autopilot_alert",
        message=context.get("message", "Autopilot alert"),
        severity=params.get("severity", "info"),
        source=context.get("source", "autopilot"),
    )
    return {"success": True, "message": "Alert sent", "params": params}


async def _restart_service_action(params: dict[str, Any], _: dict[str, Any]) -> dict[str, Any]:
    service = params.get("service", "unknown")
    return {"success": True, "message": f"Service restart requested: {service}"}


async def _cleanup_logs_action(params: dict[str, Any], _: dict[str, Any]) -> dict[str, Any]:
    days = int(params.get("older_than_days", 7))
    return {"success": True, "message": f"Log cleanup requested for files older than {days} days"}


def register_action(name: str, handler: ActionHandler) -> None:
    """Register one action handler."""
    ACTION_REGISTRY[name] = handler


def register_default_actions() -> None:
    """Ensure default handlers are registered."""
    if ACTION_REGISTRY:
        return
    register_action("noop", _noop_action)
    register_action("send_alert", _send_alert_action)
    register_action("restart_service", _restart_service_action)
    register_action("cleanup_logs", _cleanup_logs_action)


async def execute_registered_action(
    action_name: str,
    params: dict[str, Any],
    context: dict[str, Any],
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute one action by name with dry-run support."""
    register_default_actions()
    if dry_run:
        return {"success": True, "message": f"Dry-run simulated action: {action_name}", "simulated": True}
    handler = ACTION_REGISTRY.get(action_name)
    if not handler:
        return {"success": False, "message": f"Unknown action: {action_name}"}
    return await handler(params, context)
