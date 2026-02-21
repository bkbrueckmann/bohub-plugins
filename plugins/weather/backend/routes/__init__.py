"""Weather plugin – combined router (exposed as 'router' for plugin loader)."""
from plugins.weather.backend.routes.weather import router

__all__ = ["router"]
