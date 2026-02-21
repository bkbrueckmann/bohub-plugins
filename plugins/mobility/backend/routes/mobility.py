import httpx
from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile, status

from app.core.limiting import limiter, rate_limits
from app.core.security import decode_token
from app.core.settings import settings
from app.models.auth import Role
from app.services.geofence_engine import detect_geofence_events
from app.services.gpx_importer import get_track, import_gpx, list_tracks, reset_mobility_state
from app.services.mileage_analyzer import mileage_summary
from app.services.mobility_dashboard import get_mobility_dashboard
from app.services.mobility_system import integration_snapshot
from app.services.routes import route_geojson, route_overview
from app.services.tax_mileage_export import build_tax_mileage_export
from app.services.travel_expense_matcher import match_travel_expenses
from app.services.travel_pattern_ai import analyze_travel_patterns
from app.services.workday_counter import count_workdays

router = APIRouter(prefix="/api/mobility", tags=["mobility"])

_ROLE_RANK = {
    Role.readonly: 1,
    Role.user: 2,
    Role.admin: 3,
    Role.service: 4,
}

_MAX_GPX_BYTES = 10 * 1024 * 1024  # 10 MiB


def _authorize(request: Request, required_role: Role) -> None:
    if settings.environment.lower() == "dev" or settings.auth_disabled:
        return
    auth = request.headers.get("authorization", "")
    token = ""
    if auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1].strip()
    else:
        token = str(request.cookies.get("bohub_access_token", "")).strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = decode_token(token)
    if _ROLE_RANK[user.role] < _ROLE_RANK[required_role]:
        raise HTTPException(status_code=403, detail="Insufficient role")


@router.post("/gpx/import")
@limiter.limit(rate_limits.write_endpoints)
async def gpx_import(request: Request, file: UploadFile = File(...)) -> dict:
    _authorize(request, Role.admin)
    content = await file.read()
    if len(content) > _MAX_GPX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"GPX file too large (max {_MAX_GPX_BYTES} bytes)",
        )
    try:
        result = import_gpx(content, source_filename=file.filename)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid GPX: {exc}") from exc

    return {
        "creator": result.creator,
        "count": len(result.tracks),
        "tracks": [track.model_dump() for track in result.tracks],
    }


@router.get("/tracks")
@limiter.limit(rate_limits.read_endpoints)
async def tracks_list(request: Request) -> dict:
    _authorize(request, Role.readonly)
    tracks = list_tracks()
    return {"count": len(tracks), "tracks": [item.model_dump() for item in tracks]}


@router.get("/tracks/{track_id}")
@limiter.limit(rate_limits.read_endpoints)
async def tracks_get(
    request: Request,
    track_id: str,
    include_points: bool = Query(default=False),
) -> dict:
    _authorize(request, Role.readonly)
    track = get_track(track_id, include_points=include_points)
    if not track:
        raise HTTPException(status_code=404, detail="Track not found")
    return {"track": track.model_dump()}


@router.post("/reset")
@limiter.limit(rate_limits.write_endpoints)
async def reset(request: Request) -> dict:
    # Convenience endpoint for demos/tests (no-op outside dev unless admin).
    if settings.environment.lower() != "dev" and not settings.auth_disabled:
        _authorize(request, Role.admin)
    reset_mobility_state()
    return {"status": "ok"}


@router.get("/geofences/events")
@limiter.limit(rate_limits.read_endpoints)
async def geofence_events(request: Request) -> dict:
    _authorize(request, Role.readonly)
    events = detect_geofence_events()
    return {"count": len(events), "events": events}


@router.get("/workdays")
@limiter.limit(rate_limits.read_endpoints)
async def workdays(
    request: Request,
    year: int | None = Query(default=None, ge=2000, le=2200),
    month: int | None = Query(default=None, ge=1, le=12),
) -> dict:
    _authorize(request, Role.readonly)
    return count_workdays(year=year, month=month)


@router.get("/mileage")
@limiter.limit(rate_limits.read_endpoints)
async def mileage(
    request: Request,
    year: int | None = Query(default=None, ge=2000, le=2200),
    month: int | None = Query(default=None, ge=1, le=12),
) -> dict:
    _authorize(request, Role.readonly)
    return mileage_summary(year=year, month=month)


@router.get("/expenses/match")
@limiter.limit(rate_limits.read_endpoints)
async def expenses_match(
    request: Request,
    hours_tolerance: int = Query(default=24, ge=1, le=168),
) -> dict:
    _authorize(request, Role.readonly)
    return match_travel_expenses(hours_tolerance=hours_tolerance)


@router.get("/tax/export")
@limiter.limit(rate_limits.read_endpoints)
async def tax_export(
    request: Request,
    year: int | None = Query(default=None, ge=2000, le=2200),
    rate_per_km: float = Query(default=0.30, ge=0.0, le=10.0),
) -> dict:
    _authorize(request, Role.readonly)
    return build_tax_mileage_export(year=year, rate_per_km=rate_per_km)


@router.get("/routes")
@limiter.limit(rate_limits.read_endpoints)
async def routes(request: Request) -> dict:
    _authorize(request, Role.readonly)
    return route_overview()


@router.get("/routes/{track_id}/geojson")
@limiter.limit(rate_limits.read_endpoints)
async def routes_geojson(request: Request, track_id: str) -> dict:
    _authorize(request, Role.readonly)
    feature = route_geojson(track_id)
    if not feature:
        raise HTTPException(status_code=404, detail="Track not found")
    return {"feature": feature}


@router.get("/patterns")
@limiter.limit(rate_limits.read_endpoints)
async def patterns(request: Request) -> dict:
    _authorize(request, Role.readonly)
    return analyze_travel_patterns()


@router.get("/dashboard")
@limiter.limit(rate_limits.read_endpoints)
async def dashboard(
    request: Request,
    year: int | None = Query(default=None, ge=2000, le=2200),
    month: int | None = Query(default=None, ge=1, le=12),
) -> dict:
    _authorize(request, Role.readonly)
    return get_mobility_dashboard(year=year, month=month)


@router.get("/integration")
@limiter.limit(rate_limits.read_endpoints)
async def integration(
    request: Request,
    year: int | None = Query(default=None, ge=2000, le=2200),
    month: int | None = Query(default=None, ge=1, le=12),
) -> dict:
    _authorize(request, Role.readonly)
    return integration_snapshot(year=year, month=month)


@router.get("/departures")
@limiter.limit(rate_limits.read_endpoints)
async def departures(
    request: Request,
    query: str = Query(..., min_length=2, max_length=120),
    results: int = Query(default=6, ge=1, le=20),
    duration: int = Query(default=60, ge=5, le=240),
) -> dict:
    """Resolve a stop by name and return departures.

    This is a backend proxy around v6.vrr.transport.rest to avoid browser CORS issues.
    """
    _authorize(request, Role.readonly)

    bases = ("https://v6.vrr.transport.rest", "https://v6.db.transport.rest")
    headers = {"user-agent": "BoHub/1.0 (+https://bohub.synology.me)"}

    async def _fetch_json(client: httpx.AsyncClient, base: str, path: str, params: dict | None = None):
        response = await client.get(f"{base}{path}", params=params)
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}")
        return response.json() if response.content else {}

    last_error: Exception | None = None
    try:
        async with httpx.AsyncClient(timeout=12.0, headers=headers) as client:
            for base in bases:
                try:
                    locations = await _fetch_json(client, base, "/locations", {"query": query, "results": 1})
                    stop_id = (
                        (locations[0].get("id") if isinstance(locations, list) and locations else None) or None
                    )
                    if not stop_id:
                        return {"stopId": None, "departures": []}
                    dep_payload = await _fetch_json(
                        client,
                        base,
                        f"/stops/{stop_id}/departures",
                        {"results": results, "duration": duration},
                    )
                    return {"stopId": stop_id, "departures": dep_payload.get("departures", [])}
                except Exception as exc:  # noqa: BLE001 - network fallback
                    last_error = exc if isinstance(exc, Exception) else Exception("unknown error")
                    continue
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Transport API lookup failed: {exc}") from exc

    detail = str(last_error) if last_error else "Transport API nicht erreichbar"
    raise HTTPException(status_code=502, detail=f"Transport API nicht erreichbar: {detail}")
