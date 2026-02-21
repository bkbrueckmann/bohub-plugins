from fastapi import APIRouter

from .health import router as health_router
from .api_health import router as api_health_router
from .logs import router as logs_router
from .system_status import router as system_status_router
from plugins.monitoring.backend.services.health_checker import (
    health_checker,
    register_default_endpoints,
)

# Initialize health checker when this plugin is loaded
register_default_endpoints()
health_checker.start()

router = APIRouter()
for r in [health_router, api_health_router, logs_router, system_status_router]:
    router.include_router(r)
