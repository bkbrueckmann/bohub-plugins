"""Personal document management endpoints (from app/api/personal.py)

Provides document versioning and form rendering for personal use cases.
These endpoints support document lifecycle management and dynamic form generation.
"""
from fastapi import APIRouter, Body, Depends, HTTPException, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.document_versioning import create_version, list_versions
from app.services.form_generator import render_form
from app.models.personal import FormRenderRequest

router = APIRouter(
    prefix="/api/personal",
    tags=["personal"],
    dependencies=[Depends(require_role(Role.readonly))],
)


@router.post("/documents/{document_id}/versions")
@limiter.limit(rate_limits.write_endpoints)
async def add_document_version(
    request: Request,
    document_id: str,
    content_hash: str = Body(..., embed=True),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Create a new version of a document with content hash tracking."""
    version = create_version(document_id=document_id, content_hash=content_hash)
    return version.model_dump()


@router.get("/documents/{document_id}/versions")
@limiter.limit(rate_limits.read_endpoints)
async def get_document_versions(request: Request, document_id: str) -> dict:
    """List all versions of a document."""
    versions = list_versions(document_id)
    return {"total": len(versions), "versions": [item.model_dump() for item in versions]}


@router.post("/forms/render")
@limiter.limit(rate_limits.write_endpoints)
async def render_form_template(
    request: Request,
    payload: FormRenderRequest = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Render a form template with provided parameters."""
    try:
        result = render_form(payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return result.model_dump()
