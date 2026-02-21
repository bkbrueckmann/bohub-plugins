from fastapi import APIRouter, Body, Header, HTTPException, Query, Request

from app.core.limiting import limiter, rate_limits
from app.core.security import decode_token
from app.core.settings import settings
from app.core.settings import read_secret_file
from app.models.auth import Role
from app.models.finance import FinanceReceiptIngestRequest, InsuranceDocumentIngestRequest
from app.services.finance_system import (
    analytics_snapshot,
    get_budget,
    get_dashboard,
    get_health_costs,
    get_predictions,
    get_price_history,
    get_subscriptions,
    get_tax_export,
    ingest_insurance_document,
    ingest_receipt,
    integration_snapshot,
    list_insurance_policies,
    list_receipts,
    merchant_spending_summary,
)
from app.services.settings_service import get_settings

router = APIRouter(prefix="/api/finance", tags=["finance"])

_ROLE_RANK = {
    Role.readonly: 1,
    Role.user: 2,
    Role.admin: 3,
    Role.service: 4,
}


def _authorize(request: Request, required_role: Role) -> None:
    if settings.environment.lower() == "dev" or settings.auth_disabled:
        return
    auth = request.headers.get("authorization", "")
    token = ""
    if auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1].strip()
    else:
        token = str(request.cookies.get("bohub_access_token", "")).strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = decode_token(token)
    if _ROLE_RANK[user.role] < _ROLE_RANK[required_role]:
        raise HTTPException(status_code=403, detail="Insufficient role")


def _enforce_dashboard_pin(x_finance_pin: str | None) -> None:
    if settings.environment.lower() == "dev" or settings.auth_disabled:
        return
    configured = ""
    try:
        finance_settings = get_settings("finance")
        configured = str(finance_settings.get("dashboard_pin", "")).strip()
        if not configured:
            secret_path = str(finance_settings.get("dashboard_pin_secret", "")).strip()
            if secret_path:
                configured = str(read_secret_file(secret_path) or "").strip()
    except ValueError:
        configured = ""
    if not configured:
        raise HTTPException(status_code=503, detail="Finance dashboard PIN not configured")
    if (x_finance_pin or "").strip() != configured:
        raise HTTPException(status_code=403, detail="Finance dashboard PIN invalid")


@router.post("/receipts/ingest")
@limiter.limit(rate_limits.write_endpoints)
async def receipts_ingest(request: Request, payload: FinanceReceiptIngestRequest = Body(...)) -> dict:
    _authorize(request, Role.admin)
    receipt = ingest_receipt(payload)
    return {"receipt": receipt.model_dump()}


@router.get("/receipts")
@limiter.limit(rate_limits.read_endpoints)
async def receipts_list(request: Request, limit: int = Query(default=50, ge=1, le=500)) -> dict:
    _authorize(request, Role.readonly)
    receipts = list_receipts(limit=limit)
    return {"count": len(receipts), "receipts": [item.model_dump() for item in receipts]}


@router.get("/price-history/{item_name}")
@limiter.limit(rate_limits.read_endpoints)
async def receipt_price_history(request: Request, item_name: str) -> dict:
    _authorize(request, Role.readonly)
    return get_price_history(item_name)


@router.get("/budget")
@limiter.limit(rate_limits.read_endpoints)
async def budget(request: Request, monthly_limit_eur: float = Query(default=2000.0, ge=0.0)) -> dict:
    _authorize(request, Role.readonly)
    return get_budget(monthly_limit_eur=monthly_limit_eur)


@router.get("/subscriptions")
@limiter.limit(rate_limits.read_endpoints)
async def subscriptions(request: Request) -> dict:
    _authorize(request, Role.readonly)
    subs = get_subscriptions()
    return {"count": len(subs), "subscriptions": subs}


@router.get("/tax-export")
@limiter.limit(rate_limits.read_endpoints)
async def tax_export(request: Request, year: int | None = Query(default=None, ge=2000, le=2200)) -> dict:
    _authorize(request, Role.readonly)
    return get_tax_export(year=year)


@router.get("/health-costs")
@limiter.limit(rate_limits.read_endpoints)
async def health_costs(request: Request, year: int | None = Query(default=None, ge=2000, le=2200)) -> dict:
    _authorize(request, Role.readonly)
    return get_health_costs(year=year)


@router.post("/insurance/ingest")
@limiter.limit(rate_limits.write_endpoints)
async def insurance_ingest(request: Request, payload: InsuranceDocumentIngestRequest = Body(...)) -> dict:
    _authorize(request, Role.admin)
    policy = ingest_insurance_document(payload)
    return {"policy": policy.model_dump()}


@router.get("/insurance")
@limiter.limit(rate_limits.read_endpoints)
async def insurance_list(request: Request) -> dict:
    _authorize(request, Role.readonly)
    policies = list_insurance_policies()
    return {"count": len(policies), "policies": [item.model_dump() for item in policies]}


@router.get("/dashboard")
@limiter.limit(rate_limits.read_endpoints)
async def dashboard(
    request: Request,
    monthly_limit_eur: float = Query(default=2000.0, ge=0.0),
    x_finance_pin: str | None = Header(default=None),
) -> dict:
    _authorize(request, Role.admin)
    _enforce_dashboard_pin(x_finance_pin)
    return get_dashboard(monthly_limit_eur=monthly_limit_eur).model_dump()


@router.get("/predictions")
@limiter.limit(rate_limits.read_endpoints)
async def predictions(request: Request) -> dict:
    _authorize(request, Role.readonly)
    predicted = get_predictions()
    return {"count": len(predicted), "predictions": [item.model_dump() for item in predicted]}


@router.get("/analytics")
@limiter.limit(rate_limits.read_endpoints)
async def analytics(request: Request, monthly_limit_eur: float = Query(default=2000.0, ge=0.0)) -> dict:
    _authorize(request, Role.readonly)
    return analytics_snapshot(monthly_limit_eur=monthly_limit_eur)


@router.get("/spending/by-merchant")
@limiter.limit(rate_limits.read_endpoints)
async def spending_by_merchant(request: Request) -> dict:
    _authorize(request, Role.readonly)
    summary = merchant_spending_summary()
    return {"count": len(summary), "merchants": summary}


@router.get("/integration/snapshot")
@limiter.limit(rate_limits.read_endpoints)
async def integration(request: Request, monthly_limit_eur: float = Query(default=2000.0, ge=0.0)) -> dict:
    _authorize(request, Role.readonly)
    return integration_snapshot(monthly_limit_eur=monthly_limit_eur).model_dump()
