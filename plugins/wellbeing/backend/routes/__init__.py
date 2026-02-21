from fastapi import APIRouter
from .wellbeing import router as wellbeing_router
from .personal_dev import router as personal_dev_router
from .achievements import router as achievements_router

router = APIRouter()
for r in [wellbeing_router, personal_dev_router, achievements_router]:
    router.include_router(r)
