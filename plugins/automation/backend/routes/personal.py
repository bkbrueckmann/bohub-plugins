"""Personal automation endpoints (from app/api/personal.py + app/api/expiry.py)

Provides expiry tracking and OCR post-processing hooks for document automation.
These endpoints support reminder generation and expiry date extraction workflows.
"""
from fastapi import APIRouter, Body, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.expiry_tracker import extract_expiry_dates, process_ocr_document

router = APIRouter(
    prefix="/api/personal",
    tags=["personal"],
    dependencies=[Depends(require_role(Role.readonly))],
)


@router.post("/post-ocr-hook")
@limiter.limit(rate_limits.write_endpoints)
async def post_ocr_hook(
    request: Request,
    document_id: str = Body(..., embed=True),
    text: str = Body(..., embed=True),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Process OCR text for expiry reminders."""
    reminders = process_ocr_document(document_id, text)
    return {"total": len(reminders), "reminders": [item.model_dump() for item in reminders]}


@router.get("/expiry/reminders")
@limiter.limit(rate_limits.read_endpoints)
async def get_expiry_preview(
    request: Request,
    document_id: str = Body(..., embed=True),
    text: str = Body(..., embed=True),
) -> dict:
    """Preview expiry reminders from OCR text."""
    reminders = process_ocr_document(document_id, text)
    return {"total": len(reminders), "reminders": [item.model_dump() for item in reminders]}


# Expiry extraction endpoints (from app/api/expiry.py)

router_expiry = APIRouter(
    prefix="/api/expiry",
    tags=["expiry"],
    dependencies=[Depends(require_role(Role.readonly))],
)


@router_expiry.post("/extract")
@limiter.limit(rate_limits.write_endpoints)
async def extract(
    request: Request,
    source_id: str = Body(..., embed=True),
    text: str = Body(..., embed=True),
) -> dict:
    """Extract expiry dates from text."""
    reminders = extract_expiry_dates(source_id=source_id, text=text)
    return {"total": len(reminders), "items": [item.model_dump() for item in reminders]}


@router_expiry.post("/post-ocr")
@limiter.limit(rate_limits.write_endpoints)
async def post_ocr(
    request: Request,
    document_id: str = Body(..., embed=True),
    text: str = Body(..., embed=True),
) -> dict:
    """Extract expiry dates from OCR document."""
    reminders = process_ocr_document(document_id=document_id, text=text)
    return {"total": len(reminders), "items": [item.model_dump() for item in reminders]}
