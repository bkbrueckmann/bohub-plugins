from __future__ import annotations

from datetime import datetime

from app.models.finance import (
    FinanceDashboardSnapshot,
    FinanceReceipt,
    HealthCostSummary,
    InsurancePolicyRecord,
    SubscriptionCandidate,
    TaxExportReport,
)
from app.services.budget_analyzer import build_budget_snapshot
from app.services.health_costs import summarize_health_costs
from app.services.subscription_detector import detect_subscriptions
from app.services.tax_export import build_tax_export


def build_finance_dashboard(
    receipts: list[FinanceReceipt],
    insurance_policies: list[InsurancePolicyRecord],
    monthly_limit_eur: float = 2000.0,
) -> FinanceDashboardSnapshot:
    now_month = datetime.utcnow().strftime("%Y-%m")
    budget = build_budget_snapshot(receipts=receipts, monthly_limit_eur=monthly_limit_eur, month=now_month)
    subscriptions: list[SubscriptionCandidate] = detect_subscriptions(receipts)
    health_costs: HealthCostSummary = summarize_health_costs(receipts, year=datetime.utcnow().year)
    tax_preview: TaxExportReport = build_tax_export(receipts, year=datetime.utcnow().year)

    recent_receipts = sorted(receipts, key=lambda item: item.booked_at, reverse=True)[:10]
    return FinanceDashboardSnapshot(
        receipt_count=len(receipts),
        month=budget.month,
        budget=budget,
        subscriptions=subscriptions,
        recent_receipts=recent_receipts,
        health_costs=health_costs,
        insurance_policies=insurance_policies,
        tax_preview=tax_preview,
    )
