from fastapi import APIRouter
from .autopilot import router as autopilot_router
from .actions import router as actions_router
from .personal import router as personal_router, router_expiry
from .notifications import router as notifications_router
from .updates import router as updates_router
from .events import router as events_router

router = APIRouter()
router.include_router(autopilot_router)
router.include_router(actions_router)
router.include_router(personal_router)
router.include_router(router_expiry)
router.include_router(notifications_router)
router.include_router(updates_router)
router.include_router(events_router)
