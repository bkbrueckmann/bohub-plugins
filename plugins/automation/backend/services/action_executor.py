from pathlib import Path

import yaml

from app.models.chat import ChatActionPlan

_CONFIG_PATH = Path("config/llm.yaml")


def _allowed_actions() -> set[str]:
    if not _CONFIG_PATH.exists():
        return {"noop"}
    loaded = yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8")) or {}
    actions = loaded.get("allow_actions", ["noop"])
    return set(actions)


def validate_action_plan(plan: ChatActionPlan) -> ChatActionPlan:
    # 15-C: Action-Plans nur ueber Allow-List.
    plan.allowed = plan.action in _allowed_actions()
    return plan


def execute_action(plan: ChatActionPlan) -> dict:
    if not plan.allowed:
        return {"executed": False, "reason": "action_not_allowed"}
    if plan.action == "list_updates":
        return {"executed": True, "result": {"message": "Updates abrufen"}}
    if plan.action == "list_pending_approvals":
        return {"executed": True, "result": {"message": "Approvals abrufen"}}
    return {"executed": True, "result": {"message": "Noop"}}
