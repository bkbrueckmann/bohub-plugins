"""Rule loading and matching for autopilot events."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from app.models.autopilot import (
    AutopilotEvent,
    AutopilotRule,
    AutopilotRuleCreate,
    AutopilotRuleUpdate,
    EventSeverity,
)

CONFIG_PATH = Path(os.getenv("BOHUB_CONFIG_DIR", "config")) / "autopilot_rules.yaml"
_rules: list[AutopilotRule] | None = None

_SEVERITY_RANK = {
    EventSeverity.INFO: 1,
    EventSeverity.WARNING: 2,
    EventSeverity.CRITICAL: 3,
}


def _default_config() -> dict[str, Any]:
    return {
        "rules": [
            {
                "name": "Container unhealthy restart",
                "event_type": "container_unhealthy",
                "min_severity": "warning",
                "action": "restart_service",
                "params": {"service": "bohub_app"},
                "enabled": True,
                "require_approval": False,
            },
            {
                "name": "Disk full requires approval",
                "event_type": "disk_full",
                "min_severity": "critical",
                "action": "cleanup_logs",
                "params": {"older_than_days": 7},
                "enabled": True,
                "require_approval": True,
            },
            {
                "name": "Update alert notification",
                "event_type": "update_available",
                "min_severity": "info",
                "action": "send_alert",
                "params": {"severity": "info"},
                "enabled": True,
                "require_approval": False,
            },
        ]
    }


def load_rules() -> list[AutopilotRule]:
    """Load autopilot rules from yaml and fall back to defaults."""
    loaded: dict[str, Any] = {}
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as file:
            loaded = yaml.safe_load(file) or {}
    source = loaded.get("rules") or _default_config()["rules"]
    return [AutopilotRule.model_validate(item) for item in source]


def _ensure_rules_loaded() -> None:
    global _rules  # pylint: disable=global-statement
    if _rules is None:
        _rules = load_rules()


def reset_rules() -> None:
    """Reset in-memory rules to configured defaults."""
    global _rules  # pylint: disable=global-statement
    _rules = None


def list_rules() -> list[AutopilotRule]:
    """Return all current rules."""
    _ensure_rules_loaded()
    assert _rules is not None
    return list(_rules)


def create_rule(payload: AutopilotRuleCreate) -> AutopilotRule:
    """Create and store a new in-memory rule."""
    _ensure_rules_loaded()
    assert _rules is not None
    rule = AutopilotRule(**payload.model_dump())
    _rules.append(rule)
    return rule


def update_rule(rule_id: str, payload: AutopilotRuleUpdate) -> AutopilotRule | None:
    """Update one in-memory rule."""
    _ensure_rules_loaded()
    assert _rules is not None
    for index, rule in enumerate(_rules):
        if rule.id == rule_id:
            merged = rule.model_dump()
            merged.update(payload.model_dump(exclude_none=True))
            merged["updated_at"] = datetime.utcnow()
            updated = AutopilotRule.model_validate(merged)
            _rules[index] = updated
            return updated
    return None


def delete_rule(rule_id: str) -> bool:
    """Delete one in-memory rule."""
    _ensure_rules_loaded()
    assert _rules is not None
    old_len = len(_rules)
    _rules[:] = [rule for rule in _rules if rule.id != rule_id]
    return len(_rules) != old_len


def _rule_matches_event(rule: AutopilotRule, event: AutopilotEvent) -> bool:
    if not rule.enabled:
        return False
    if rule.event_type not in (event.event_type, "*"):
        return False
    return _SEVERITY_RANK[event.severity] >= _SEVERITY_RANK[rule.min_severity]


def match_rules(event: AutopilotEvent) -> list[AutopilotRule]:
    """Return all enabled rules matching one event."""
    return [rule for rule in list_rules() if _rule_matches_event(rule, event)]
