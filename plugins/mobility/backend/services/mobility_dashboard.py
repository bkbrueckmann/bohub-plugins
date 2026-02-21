from __future__ import annotations

from app.services.geofence_engine import detect_geofence_events
from app.services.mileage_analyzer import mileage_summary
from app.services.tax_mileage_export import build_tax_mileage_export
from app.services.travel_expense_matcher import match_travel_expenses
from app.services.travel_pattern_ai import analyze_travel_patterns
from app.services.workday_counter import count_workdays


def get_mobility_dashboard(year: int | None = None, month: int | None = None) -> dict:
    workdays = count_workdays(year=year, month=month)
    mileage = mileage_summary(year=year, month=month)
    expenses = match_travel_expenses()
    patterns = analyze_travel_patterns()
    tax = build_tax_mileage_export(year=year)
    geofence_events = detect_geofence_events()

    return {
        "year": year,
        "month": month,
        "workdays": {
            "days_total": workdays["days_total"],
            "detected": workdays["workdays_detected"],
        },
        "mileage": {
            "business_km": mileage["business_km"],
            "private_km": mileage["private_km"],
            "total_km": mileage["total_km"],
        },
        "expenses": {
            "matched_count": expenses["matched_count"],
            "matched_amount_eur": expenses["matched_amount_eur"],
        },
        "tax": {
            "deductible_total_eur": tax["deductible_total_eur"],
            "rows_count": tax["rows_count"],
        },
        "patterns": patterns,
        "geofence_events_last_20": geofence_events[:20],
    }
