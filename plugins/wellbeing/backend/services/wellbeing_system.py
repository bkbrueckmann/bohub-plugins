from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from statistics import mean
from uuid import uuid4

from app.services.settings_service import get_settings

_HABIT_EVENTS: list[dict] = []
_SLEEP_SESSIONS: list[dict] = []
_MEAL_ENTRIES: list[dict] = []
_WORKOUT_ENTRIES: list[dict] = []


def add_habit_event(habit: str, status: str = "done", timestamp: datetime | None = None) -> dict:
    event = {
        "id": str(uuid4()),
        "habit": habit.strip() or "habit",
        "status": status.strip().lower() or "done",
        "timestamp": (timestamp or datetime.utcnow()).isoformat(),
    }
    _HABIT_EVENTS.append(event)
    return event


def list_habit_events(limit: int = 200) -> list[dict]:
    safe = max(1, min(limit, 1000))
    return sorted(_HABIT_EVENTS, key=lambda item: item["timestamp"], reverse=True)[:safe]


def habit_summary() -> dict:
    events = list_habit_events(limit=1000)
    by_status = Counter(item["status"] for item in events)
    completion = by_status.get("done", 0)
    total = max(1, len(events))
    return {
        "events_total": len(events),
        "completed": completion,
        "completion_ratio": round(completion / total, 3),
        "status_counts": dict(by_status),
    }


def add_sleep_session(
    start_time: datetime,
    end_time: datetime,
    quality: int = 3,
) -> dict:
    if end_time <= start_time:
        end_time = start_time + timedelta(hours=1)
    duration_h = max(0.0, (end_time - start_time).total_seconds() / 3600.0)
    session = {
        "id": str(uuid4()),
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
        "duration_h": round(duration_h, 2),
        "quality": max(1, min(5, int(quality))),
    }
    _SLEEP_SESSIONS.append(session)
    return session


def analyze_sleep_patterns() -> dict:
    if not _SLEEP_SESSIONS:
        return {
            "sessions_total": 0,
            "avg_duration_h": 0.0,
            "avg_quality": 0.0,
            "status": "no_data",
        }
    avg_duration = mean(item["duration_h"] for item in _SLEEP_SESSIONS)
    avg_quality = mean(item["quality"] for item in _SLEEP_SESSIONS)
    status = "good"
    if avg_duration < 6.0 or avg_quality < 2.5:
        status = "warning"
    return {
        "sessions_total": len(_SLEEP_SESSIONS),
        "avg_duration_h": round(avg_duration, 2),
        "avg_quality": round(avg_quality, 2),
        "status": status,
    }


def add_meal_entry(
    meal_name: str,
    calories_kcal: float,
    protein_g: float = 0.0,
    carbs_g: float = 0.0,
    fat_g: float = 0.0,
    timestamp: datetime | None = None,
) -> dict:
    entry = {
        "id": str(uuid4()),
        "meal_name": meal_name.strip() or "meal",
        "timestamp": (timestamp or datetime.utcnow()).isoformat(),
        "calories_kcal": max(0.0, round(float(calories_kcal), 2)),
        "protein_g": max(0.0, round(float(protein_g), 2)),
        "carbs_g": max(0.0, round(float(carbs_g), 2)),
        "fat_g": max(0.0, round(float(fat_g), 2)),
    }
    _MEAL_ENTRIES.append(entry)
    return entry


def nutrition_summary() -> dict:
    totals = {
        "entries_total": len(_MEAL_ENTRIES),
        "calories_kcal": round(sum(item["calories_kcal"] for item in _MEAL_ENTRIES), 2),
        "protein_g": round(sum(item["protein_g"] for item in _MEAL_ENTRIES), 2),
        "carbs_g": round(sum(item["carbs_g"] for item in _MEAL_ENTRIES), 2),
        "fat_g": round(sum(item["fat_g"] for item in _MEAL_ENTRIES), 2),
    }
    return totals


def add_workout_entry(
    activity: str,
    duration_min: int,
    calories_burned: float = 0.0,
    timestamp: datetime | None = None,
) -> dict:
    workout = {
        "id": str(uuid4()),
        "activity": activity.strip() or "workout",
        "timestamp": (timestamp or datetime.utcnow()).isoformat(),
        "duration_min": max(1, int(duration_min)),
        "calories_burned": max(0.0, round(float(calories_burned), 2)),
    }
    _WORKOUT_ENTRIES.append(workout)
    return workout


def fitness_progress() -> dict:
    total_minutes = sum(item["duration_min"] for item in _WORKOUT_ENTRIES)
    total_burned = sum(item["calories_burned"] for item in _WORKOUT_ENTRIES)
    return {
        "workouts_total": len(_WORKOUT_ENTRIES),
        "minutes_total": int(total_minutes),
        "calories_burned_total": round(total_burned, 2),
    }


def routine_optimizer() -> dict:
    habits = habit_summary()
    sleep = analyze_sleep_patterns()
    suggestions: list[str] = []
    if habits["completion_ratio"] < 0.6:
        suggestions.append("Gewohnheiten in kleinere Schritte aufteilen und feste Triggerzeiten setzen.")
    if sleep["sessions_total"] > 0 and sleep["avg_duration_h"] < 7.0:
        suggestions.append("30 Minuten frueher schlafen gehen und feste Aufstehzeit beibehalten.")
    if not suggestions:
        suggestions.append("Aktuelle Routine stabil halten und pro Woche nur eine neue Gewohnheit hinzufuegen.")
    return {
        "habit_completion_ratio": habits["completion_ratio"],
        "sleep_avg_duration_h": sleep["avg_duration_h"],
        "suggestions": suggestions,
    }


def health_risk_prediction() -> dict:
    cfg = get_settings("wellbeing")
    consent = bool(cfg.get("consent_health_data", False))
    sleep = analyze_sleep_patterns()
    nutrition = nutrition_summary()
    fitness = fitness_progress()

    risk_score = 0.2
    if sleep["sessions_total"] > 0 and sleep["avg_duration_h"] < 6.0:
        risk_score += 0.3
    if nutrition["entries_total"] > 0 and nutrition["calories_kcal"] / max(nutrition["entries_total"], 1) > 1200:
        risk_score += 0.2
    if fitness["minutes_total"] < 60:
        risk_score += 0.2
    risk_score = round(min(1.0, risk_score), 3)

    return {
        "consent_health_data": consent,
        "risk_score": risk_score,
        "risk_level": "high" if risk_score >= 0.7 else "medium" if risk_score >= 0.4 else "low",
        "disclaimer": "Dies ist keine medizinische Diagnose. Bei gesundheitlichen Fragen bitte Arzt konsultieren.",
    }


def mental_load_detection() -> dict:
    habits = habit_summary()
    sleep = analyze_sleep_patterns()
    load = 0.2
    if habits["completion_ratio"] < 0.5:
        load += 0.4
    if sleep["sessions_total"] > 0 and sleep["avg_quality"] < 3.0:
        load += 0.3
    score = round(min(1.0, load), 3)
    return {
        "mental_load_score": score,
        "status": "high" if score >= 0.7 else "medium" if score >= 0.4 else "low",
        "drivers": {
            "habit_completion_ratio": habits["completion_ratio"],
            "sleep_quality": sleep["avg_quality"],
        },
    }


def life_balance_optimization() -> dict:
    fitness = fitness_progress()
    habits = habit_summary()
    sleep = analyze_sleep_patterns()
    tips = []
    if fitness["minutes_total"] < 120:
        tips.append("Bewegung in den Kalender blocken (mindestens 3x40 Minuten pro Woche).")
    if sleep["avg_duration_h"] and sleep["avg_duration_h"] < 7.0:
        tips.append("Abendroutine vereinfachen: 60 Minuten vor Schlafen keine Displays.")
    if habits["completion_ratio"] < 0.7:
        tips.append("Nur 1-2 Kerngewohnheiten priorisieren, statt zu viele parallel.")
    if not tips:
        tips.append("Balance ist stabil. Fokus auf Konstanz und kleine Verbesserungen.")
    return {"tips": tips}


def wellbeing_dashboard() -> dict:
    return {
        "generated_at": datetime.utcnow().isoformat(),
        "habits": habit_summary(),
        "sleep": analyze_sleep_patterns(),
        "nutrition": nutrition_summary(),
        "fitness": fitness_progress(),
        "mental_load": mental_load_detection(),
        "health_risk": health_risk_prediction(),
    }


def wellbeing_integration_snapshot() -> dict:
    cfg = get_settings("wellbeing")
    dashboard = wellbeing_dashboard()
    return {
        "generated_at": datetime.utcnow().isoformat(),
        "consent_health_data": bool(cfg.get("consent_health_data", False)),
        "retention_days": int(cfg.get("retention_days", 365)),
        "dashboard": dashboard,
        "routine_optimizer": routine_optimizer(),
        "life_balance": life_balance_optimization(),
    }


def reset_wellbeing_state() -> None:
    _HABIT_EVENTS.clear()
    _SLEEP_SESSIONS.clear()
    _MEAL_ENTRIES.clear()
    _WORKOUT_ENTRIES.clear()
