from fastapi import APIRouter
from .documents import router as documents_router
from .document_timeline import router as timeline_router
from .doc_insights import router as insights_router
from .personal import router as personal_router
from .privacy import router as privacy_router

router = APIRouter()
router.include_router(documents_router)
router.include_router(timeline_router)
router.include_router(insights_router)
router.include_router(personal_router)
router.include_router(privacy_router)
