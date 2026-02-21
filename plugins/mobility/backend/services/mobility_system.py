from __future__ import annotations

from datetime import datetime

from app.services.gpx_importer import list_tracks
from app.services.mobility_dashboard import get_mobility_dashboard
from app.services.routes import route_overview


def integration_snapshot(year: int | None = None, month: int | None = None) -> dict:
    dashboard = get_mobility_dashboard(year=year, month=month)
    routes = route_overview()
    tracks = list_tracks()
    return {
        "generated_at": datetime.utcnow().isoformat(),
        "tracks_total": len(tracks),
        "routes_total": routes["count"],
        "dashboard": dashboard,
        "health": {
            "state": "ok" if tracks else "warning",
            "reason": "tracks_available" if tracks else "no_tracks_imported",
        },
    }
