from fastapi import APIRouter
from .chat import router as chat_router
from .ai import router as ai_router
from .ai_life import router as ai_life_router
from .advanced_ai import router as advanced_ai_router

router = APIRouter()
for r in [chat_router, ai_router, ai_life_router, advanced_ai_router]:
    router.include_router(r)
