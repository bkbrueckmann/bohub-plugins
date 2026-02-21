from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from statistics import mean
from uuid import uuid4

_GOALS: list[dict] = []
_TIME_ENTRIES: list[dict] = []
_FOCUS_SESSIONS: list[dict] = []
_DISTRACTIONS: list[dict] = []


def add_goal(
    title: str,
    category: str = "general",
    target_value: float = 1.0,
    current_value: float = 0.0,
    due_date: datetime | None = None,
) -> dict:
    goal = {
        "id": str(uuid4()),
        "title": title.strip() or "goal",
        "category": category.strip().lower() or "general",
        "target_value": max(0.01, float(target_value)),
        "current_value": max(0.0, float(current_value)),
        "due_date": due_date.isoformat() if due_date else None,
        "created_at": datetime.utcnow().isoformat(),
    }
    _GOALS.append(goal)
    return goal


def update_goal_progress(goal_id: str, current_value: float) -> dict | None:
    for goal in _GOALS:
        if goal["id"] == goal_id:
            goal["current_value"] = max(0.0, float(current_value))
            goal["updated_at"] = datetime.utcnow().isoformat()
            return goal
    return None


def list_goals(limit: int = 200) -> list[dict]:
    safe = max(1, min(limit, 1000))
    ordered = sorted(_GOALS, key=lambda item: item["created_at"], reverse=True)
    return [goal_with_progress(item) for item in ordered[:safe]]


def goal_with_progress(goal: dict) -> dict:
    target = max(0.01, float(goal["target_value"]))
    current = max(0.0, float(goal["current_value"]))
    ratio = min(1.0, current / target)
    return {**goal, "progress_ratio": round(ratio, 3), "completed": ratio >= 1.0}


def goal_tracking_snapshot() -> dict:
    goals = list_goals(limit=1000)
    completed = sum(1 for item in goals if item["completed"])
    return {
        "goals_total": len(goals),
        "completed": completed,
        "completion_ratio": round(completed / max(1, len(goals)), 3),
        "goals": goals,
    }


def add_time_entry(category: str, duration_min: int, timestamp: datetime | None = None) -> dict:
    entry = {
        "id": str(uuid4()),
        "category": category.strip().lower() or "other",
        "duration_min": max(1, int(duration_min)),
        "timestamp": (timestamp or datetime.utcnow()).isoformat(),
    }
    _TIME_ENTRIES.append(entry)
    return entry


def time_allocation_snapshot() -> dict:
    by_category: dict[str, int] = defaultdict(int)
    for item in _TIME_ENTRIES:
        by_category[item["category"]] += int(item["duration_min"])
    total = sum(by_category.values())
    breakdown = [
        {
            "category": category,
            "minutes": minutes,
            "ratio": round(minutes / max(1, total), 3),
        }
        for category, minutes in sorted(by_category.items(), key=lambda x: x[1], reverse=True)
    ]
    return {"entries_total": len(_TIME_ENTRIES), "minutes_total": total, "breakdown": breakdown}


def add_focus_session(duration_min: int, quality: int = 3, timestamp: datetime | None = None) -> dict:
    session = {
        "id": str(uuid4()),
        "duration_min": max(1, int(duration_min)),
        "quality": max(1, min(5, int(quality))),
        "timestamp": (timestamp or datetime.utcnow()).isoformat(),
    }
    _FOCUS_SESSIONS.append(session)
    return session


def focus_snapshot() -> dict:
    total_min = sum(item["duration_min"] for item in _FOCUS_SESSIONS)
    avg_quality = mean(item["quality"] for item in _FOCUS_SESSIONS) if _FOCUS_SESSIONS else 0.0
    return {
        "sessions_total": len(_FOCUS_SESSIONS),
        "minutes_total": total_min,
        "avg_quality": round(avg_quality, 2),
    }


def add_distraction_event(kind: str, severity: int = 2, timestamp: datetime | None = None) -> dict:
    event = {
        "id": str(uuid4()),
        "kind": kind.strip().lower() or "other",
        "severity": max(1, min(5, int(severity))),
        "timestamp": (timestamp or datetime.utcnow()).isoformat(),
    }
    _DISTRACTIONS.append(event)
    return event


def distraction_snapshot() -> dict:
    by_kind = Counter(item["kind"] for item in _DISTRACTIONS)
    avg_severity = mean(item["severity"] for item in _DISTRACTIONS) if _DISTRACTIONS else 0.0
    return {
        "events_total": len(_DISTRACTIONS),
        "avg_severity": round(avg_severity, 2),
        "top_kinds": by_kind.most_common(5),
    }


def motivation_analysis() -> dict:
    goals = goal_tracking_snapshot()
    focus = focus_snapshot()
    distractions = distraction_snapshot()
    score = 0.3
    score += goals["completion_ratio"] * 0.4
    score += min(0.3, focus["minutes_total"] / 600.0)
    score -= min(0.3, distractions["events_total"] / 20.0)
    score = round(max(0.0, min(1.0, score)), 3)
    return {"motivation_score": score, "status": "high" if score > 0.7 else "medium" if score > 0.4 else "low"}


def productivity_prediction() -> dict:
    focus = focus_snapshot()
    distractions = distraction_snapshot()
    risk = min(1.0, (distractions["events_total"] / 20.0) + (1.0 - min(1.0, focus["avg_quality"] / 5.0)))
    productivity = round(max(0.0, 1.0 - risk), 3)
    return {
        "predicted_productivity": productivity,
        "focus_minutes": focus["minutes_total"],
        "distraction_events": distractions["events_total"],
    }


def achievement_timeline() -> dict:
    completed = [goal for goal in list_goals(limit=1000) if goal["completed"]]
    timeline = [
        {
            "type": "goal_completed",
            "title": item["title"],
            "timestamp": item.get("updated_at") or item["created_at"],
        }
        for item in completed
    ]
    return {"count": len(timeline), "timeline": sorted(timeline, key=lambda x: x["timestamp"], reverse=True)}


def personal_insights_snapshot() -> dict:
    return {
        "generated_at": datetime.utcnow().isoformat(),
        "goals": goal_tracking_snapshot(),
        "motivation": motivation_analysis(),
        "time_allocation": time_allocation_snapshot(),
        "productivity": productivity_prediction(),
        "focus": focus_snapshot(),
        "distractions": distraction_snapshot(),
    }


def life_strategy_simulation() -> dict:
    motivation = motivation_analysis()
    productivity = productivity_prediction()
    score = round((motivation["motivation_score"] + productivity["predicted_productivity"]) / 2.0, 3)
    scenarios = [
        {
            "name": "Konservativ",
            "description": "Stabilisieren, priorisieren, weniger neue Ziele parallel.",
            "success_probability": round(max(0.1, score * 0.9), 3),
        },
        {
            "name": "Ambitioniert",
            "description": "Mehr Fokuszeit, dafuer hoehere Belastung.",
            "success_probability": round(max(0.05, score * 0.75), 3),
        },
    ]
    return {"strategy_score": score, "scenarios": scenarios}


def personal_dev_integration_snapshot() -> dict:
    return {
        "generated_at": datetime.utcnow().isoformat(),
        "insights": personal_insights_snapshot(),
        "achievements": achievement_timeline(),
        "life_strategy": life_strategy_simulation(),
    }


def reset_personal_dev_state() -> None:
    _GOALS.clear()
    _TIME_ENTRIES.clear()
    _FOCUS_SESSIONS.clear()
    _DISTRACTIONS.clear()
