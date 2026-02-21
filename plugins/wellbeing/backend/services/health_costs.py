from __future__ import annotations

from datetime import datetime

from app.models.finance import FinanceReceipt, HealthCostEntry, HealthCostSummary

_HEALTH_CATEGORIES = {"Gesundheit"}
_HEALTH_MERCHANT_HINTS = {"APOTHEKE", "TK", "AOK", "ARZT", "KLINIK"}


def summarize_health_costs(receipts: list[FinanceReceipt], year: int | None = None) -> HealthCostSummary:
    target_year = year or datetime.utcnow().year
    entries: list[HealthCostEntry] = []
    total = 0.0

    for item in receipts:
        if item.booked_at.year != target_year:
            continue
        merchant_upper = item.merchant.upper()
        is_health = item.category in _HEALTH_CATEGORIES or any(hint in merchant_upper for hint in _HEALTH_MERCHANT_HINTS)
        if not is_health:
            continue
        entries.append(
            HealthCostEntry(
                receipt_id=item.receipt_id,
                booked_date=item.booked_at.date(),
                merchant=item.merchant,
                amount_eur=item.total_eur,
                note="Plausibler Gesundheitsbeleg",
            )
        )
        total += item.total_eur

    reimbursable = round(total * 0.45, 2)
    return HealthCostSummary(
        year=target_year,
        total_costs_eur=round(total, 2),
        estimated_reimbursable_eur=reimbursable,
        entries=entries,
    )
