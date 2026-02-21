from fastapi import APIRouter, Request

from app.core.limiting import limiter, rate_limits
from app.services.document_intelligence import document_insights

router = APIRouter(prefix="/api/doc-insights", tags=["doc-insights"])


@router.get("/")
@limiter.limit(rate_limits.read_endpoints)
async def insights(request: Request) -> dict:
    return document_insights().model_dump()
