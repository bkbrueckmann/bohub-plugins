"""Privacy scanning endpoints (from app/api/privacy.py)

Provides text and document scanning for privacy-sensitive content.
These endpoints support privacy policy compliance and OCR post-processing.
"""
from fastapi import APIRouter, Body, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.privacy import PrivacyScanResult
from app.services.privacy_scanner import post_ocr_privacy_hook, scan_text_for_privacy

router = APIRouter(
    prefix="/api/privacy",
    tags=["privacy"],
    dependencies=[Depends(require_role(Role.readonly))],
)


@router.post("/scan", response_model=PrivacyScanResult)
@limiter.limit(rate_limits.write_endpoints)
async def scan_privacy(
    request: Request,
    source_id: str = Body(..., embed=True),
    text: str = Body(..., embed=True),
    _user=Depends(require_role(Role.admin)),
) -> PrivacyScanResult:
    """Scan text for privacy-sensitive content."""
    return scan_text_for_privacy(source_id, text)


@router.post("/post-ocr", response_model=PrivacyScanResult)
@limiter.limit(rate_limits.write_endpoints)
async def scan_ocr(
    request: Request,
    document_id: str = Body(..., embed=True),
    text: str = Body(..., embed=True),
    _user=Depends(require_role(Role.admin)),
) -> PrivacyScanResult:
    """Scan OCR document for privacy-sensitive content."""
    return post_ocr_privacy_hook(document_id, text)
