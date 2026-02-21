from fastapi import APIRouter
from .dsm import router as dsm_router
from .fritzbox import router as fritzbox_router
from .energy import router as energy_router
from .solar import router as solar_router
from .fan_api import router as fan_router

router = APIRouter()
for r in [dsm_router, fritzbox_router, energy_router, solar_router, fan_router]:
    router.include_router(r)
