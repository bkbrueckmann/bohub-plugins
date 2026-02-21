from __future__ import annotations

from datetime import datetime
from statistics import mean

from app.services.energy_system import aggregate_energy_modules
from app.services.finance_system import analytics_snapshot as finance_analytics_snapshot
from app.services.personal_dev_system import personal_dev_integration_snapshot
from app.services.settings_service import get_settings
from app.services.wellbeing_system import wellbeing_dashboard


def life_data_aggregation() -> dict:
    wellbeing = wellbeing_dashboard()
    personal = personal_dev_integration_snapshot()
    finance = finance_analytics_snapshot()
    energy = aggregate_energy_modules()
    return {
        "generated_at": datetime.utcnow().isoformat(),
        "wellbeing": wellbeing,
        "personal_development": personal,
        "finance": finance,
        "energy": {
            "health": "ok" if not energy.get("notifications") else "warning",
            "average_watts": energy.get("stats", {}).get("average_watts"),
            "peak_watts": energy.get("stats", {}).get("peak_watts"),
        },
    }


def behavior_prediction() -> dict:
    aggregate = life_data_aggregation()
    motivation = (
        aggregate.get("personal_development", {})
        .get("insights", {})
        .get("motivation", {})
        .get("motivation_score", 0.5)
    )
    mental_load = aggregate.get("wellbeing", {}).get("mental_load", {}).get("mental_load_score", 0.5)
    prediction_score = round(max(0.0, min(1.0, (motivation * 0.6) + ((1.0 - mental_load) * 0.4))), 3)
    return {
        "prediction_score": prediction_score,
        "next_week_trend": "improving" if prediction_score >= 0.65 else "stable" if prediction_score >= 0.45 else "declining",
    }


def decision_support() -> dict:
    prediction = behavior_prediction()
    options = [
        {
            "id": "reduce_context_switching",
            "title": "Kontextwechsel reduzieren",
            "impact_score": round(prediction["prediction_score"] * 0.9, 3),
            "effort": "mittel",
        },
        {
            "id": "increase_focus_blocks",
            "title": "Mehr Fokusbloecke planen",
            "impact_score": round(min(1.0, prediction["prediction_score"] + 0.1), 3),
            "effort": "niedrig",
        },
    ]
    return {"generated_at": datetime.utcnow().isoformat(), "options": options}


def scenario_simulation() -> dict:
    support = decision_support()
    scenarios = []
    for option in support["options"]:
        scenarios.append(
            {
                "scenario": option["id"],
                "base_impact": option["impact_score"],
                "best_case": round(min(1.0, option["impact_score"] + 0.15), 3),
                "worst_case": round(max(0.0, option["impact_score"] - 0.2), 3),
            }
        )
    return {"generated_at": datetime.utcnow().isoformat(), "scenarios": scenarios}


def risk_assessment() -> dict:
    aggregate = life_data_aggregation()
    risk_signals = []
    mental = aggregate["wellbeing"]["mental_load"]["mental_load_score"]
    if mental >= 0.7:
        risk_signals.append("mental_load_high")
    budget_ratio = aggregate["finance"].get("budget_usage_ratio", 0.0)
    if budget_ratio >= 0.9:
        risk_signals.append("budget_near_limit")
    energy_health = aggregate.get("energy", {}).get("health", "unknown")
    if energy_health in {"warning", "error"}:
        risk_signals.append("energy_health_warning")
    risk_score = round(min(1.0, 0.2 + (len(risk_signals) * 0.2)), 3)
    return {"risk_score": risk_score, "signals": risk_signals}


def opportunity_detection() -> dict:
    aggregate = life_data_aggregation()
    opportunities = []
    if aggregate["wellbeing"]["sleep"]["avg_duration_h"] < 7:
        opportunities.append("Schlafdauer verbessern fuer stabilere Leistung.")
    if aggregate["personal_development"]["insights"]["time_allocation"]["minutes_total"] < 300:
        opportunities.append("Zeittracking erweitern fuer bessere Priorisierung.")
    if not opportunities:
        opportunities.append("Aktuelles Verhalten stabil. Fokus auf inkrementelle Optimierung.")
    return {"count": len(opportunities), "items": opportunities}


def long_term_planning() -> dict:
    scenario = scenario_simulation()
    avg_impact = mean(item["base_impact"] for item in scenario["scenarios"]) if scenario["scenarios"] else 0.0
    return {
        "horizon_months": int(get_settings("ailife").get("long_term_horizon_months", 12)),
        "planning_score": round(avg_impact, 3),
        "milestones": [
            {"month": 1, "focus": "Stabilisierung von Routinen"},
            {"month": 3, "focus": "Messbare Fortschritte bei Fokus und Zielen"},
            {"month": 6, "focus": "Strategische Anpassung der Prioritaeten"},
            {"month": 12, "focus": "Jahresreview und neue Zielsetzung"},
        ],
    }


def life_dashboard() -> dict:
    return {
        "generated_at": datetime.utcnow().isoformat(),
        "behavior": behavior_prediction(),
        "risk": risk_assessment(),
        "opportunities": opportunity_detection(),
        "long_term": long_term_planning(),
    }


def recommendation_engine() -> dict:
    cfg = get_settings("ailife")
    support = decision_support()
    recommendations = [
        {
            "id": item["id"],
            "title": item["title"],
            "confidence": item["impact_score"],
            "approval_required": bool(cfg.get("human_approval_required", True)),
            "auto_execute": False,
        }
        for item in support["options"]
    ]
    return {"generated_at": datetime.utcnow().isoformat(), "recommendations": recommendations}


def ai_life_integration_snapshot() -> dict:
    return {
        "generated_at": datetime.utcnow().isoformat(),
        "aggregation": life_data_aggregation(),
        "dashboard": life_dashboard(),
        "recommendations": recommendation_engine(),
        "security": {
            "data_minimization": True,
            "automatic_actions_enabled": False,
            "note": "Predictions sind nur informativ, keine automatischen Aktionen.",
        },
    }
