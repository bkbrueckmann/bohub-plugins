from fastapi import APIRouter, Query, Request

from app.core.limiting import limiter, rate_limits
from app.services.document_intelligence import document_timeline

router = APIRouter(prefix="/api/document-timeline", tags=["document-timeline"])


@router.get("/")
@limiter.limit(rate_limits.read_endpoints)
async def timeline(request: Request, limit: int = Query(default=50, ge=1, le=500)) -> dict:
    return {"timeline": document_timeline(limit=limit)}
