"""Network plugin – combined router (exposed as 'router' for plugin loader)."""
from fastapi import APIRouter

from plugins.network.backend.routes.network import router as _network_router
from plugins.network.backend.routes.ssh import router as _ssh_router

router = APIRouter()
router.include_router(_network_router)
router.include_router(_ssh_router)
