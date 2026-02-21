from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from app.models.finance import (
    FinanceDashboardSnapshot,
    FinanceReceipt,
    FinanceReceiptIngestRequest,
    FinanceSystemSnapshot,
    InsuranceDocumentIngestRequest,
    InsurancePolicyRecord,
    PricePoint,
    SpendingPrediction,
)
from app.services.budget_analyzer import build_budget_snapshot
from app.services.finance_dashboard import build_finance_dashboard
from app.services.health_costs import summarize_health_costs
from app.services.insurance_monitor import parse_insurance_document
from app.services.price_history import build_price_history, summarize_price_trend
from app.services.receipt_parser import parse_receipt_text
from app.services.spending_predictor import predict_spending
from app.services.subscription_detector import detect_subscriptions
from app.services.tax_export import build_tax_export

_RECEIPTS: list[FinanceReceipt] = []
_INSURANCE_POLICIES: list[InsurancePolicyRecord] = []


def ingest_receipt(payload: FinanceReceiptIngestRequest) -> FinanceReceipt:
    receipt = parse_receipt_text(
        text=payload.text,
        source=payload.source,
        document_id=payload.document_id,
        booked_at=payload.booked_at,
    )
    _RECEIPTS.append(receipt)
    return receipt


def list_receipts(limit: int = 100) -> list[FinanceReceipt]:
    ordered = sorted(_RECEIPTS, key=lambda item: item.booked_at, reverse=True)
    return ordered[: max(1, min(limit, 500))]


def ingest_insurance_document(payload: InsuranceDocumentIngestRequest) -> InsurancePolicyRecord:
    policy = parse_insurance_document(payload.text, source_document_id=payload.document_id)
    _INSURANCE_POLICIES.append(policy)
    return policy


def list_insurance_policies() -> list[InsurancePolicyRecord]:
    return sorted(_INSURANCE_POLICIES, key=lambda item: item.provider)


def get_price_history(item_name: str) -> dict:
    history = build_price_history(_RECEIPTS)
    points = history.get(item_name.lower(), [])
    return {
        "item_name": item_name,
        "points": [point.model_dump() for point in points],
        "trend": summarize_price_trend(points),
    }


def get_budget(monthly_limit_eur: float = 2000.0, month: str | None = None) -> dict:
    return build_budget_snapshot(_RECEIPTS, monthly_limit_eur=monthly_limit_eur, month=month).model_dump()


def get_subscriptions() -> list[dict]:
    return [item.model_dump() for item in detect_subscriptions(_RECEIPTS)]


def get_tax_export(year: int | None = None) -> dict:
    return build_tax_export(_RECEIPTS, year=year).model_dump()


def get_health_costs(year: int | None = None) -> dict:
    return summarize_health_costs(_RECEIPTS, year=year).model_dump()


def get_dashboard(monthly_limit_eur: float = 2000.0) -> FinanceDashboardSnapshot:
    return build_finance_dashboard(
        receipts=_RECEIPTS,
        insurance_policies=_INSURANCE_POLICIES,
        monthly_limit_eur=monthly_limit_eur,
    )


def get_predictions() -> list[SpendingPrediction]:
    return predict_spending(_RECEIPTS)


def integration_snapshot(monthly_limit_eur: float = 2000.0) -> FinanceSystemSnapshot:
    dashboard = get_dashboard(monthly_limit_eur=monthly_limit_eur)
    predictions = get_predictions()
    history = build_price_history(_RECEIPTS)
    points = sum(len(series) for series in history.values())
    return FinanceSystemSnapshot(
        dashboard=dashboard,
        predictions=predictions,
        price_history_points=points,
    )


def analytics_snapshot(monthly_limit_eur: float = 2000.0) -> dict:
    snapshot = integration_snapshot(monthly_limit_eur=monthly_limit_eur)
    return {
        "generated_at": snapshot.generated_at.isoformat(),
        "receipt_count": snapshot.dashboard.receipt_count,
        "budget_usage_ratio": snapshot.dashboard.budget.usage_ratio,
        "subscription_count": len(snapshot.dashboard.subscriptions),
        "health_costs_eur": snapshot.dashboard.health_costs.total_costs_eur,
        "deductible_tax_eur": snapshot.dashboard.tax_preview.deductible_total_eur,
        "price_history_points": snapshot.price_history_points,
    }


def merchant_spending_summary() -> list[dict]:
    summary: dict[str, float] = defaultdict(float)
    for receipt in _RECEIPTS:
        summary[receipt.merchant] += receipt.total_eur
    return [
        {"merchant": merchant, "spent_eur": round(value, 2)}
        for merchant, value in sorted(summary.items(), key=lambda item: item[1], reverse=True)
    ]


def reset_finance_state() -> None:
    _RECEIPTS.clear()
    _INSURANCE_POLICIES.clear()
