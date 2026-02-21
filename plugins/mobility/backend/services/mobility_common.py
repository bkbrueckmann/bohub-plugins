from __future__ import annotations

import math
from datetime import date, datetime, timezone

from app.models.mobility import GPXPoint, GPXTrackDetail


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r * c


def point_day(point: GPXPoint) -> date | None:
    if not point.time:
        return None
    dt = point.time
    if dt.tzinfo is None:
        return dt.date()
    return dt.astimezone(timezone.utc).date()


def track_day(track: GPXTrackDetail) -> date | None:
    if track.start_time:
        return point_day(GPXPoint(lat=0.0, lon=0.0, time=track.start_time))
    if track.end_time:
        return point_day(GPXPoint(lat=0.0, lon=0.0, time=track.end_time))
    if track.imported_at:
        return track.imported_at.date()
    return None


def in_zone(
    lat: float,
    lon: float,
    center_lat: float | None,
    center_lon: float | None,
    radius_m: float,
) -> bool:
    if center_lat is None or center_lon is None:
        return False
    return haversine_m(lat, lon, center_lat, center_lon) <= max(0.0, radius_m)


def point_zone(point: GPXPoint, config: dict) -> str:
    home = config.get("home", {}) if isinstance(config.get("home"), dict) else {}
    work = config.get("work", {}) if isinstance(config.get("work"), dict) else {}
    if in_zone(
        point.lat,
        point.lon,
        _float(home.get("lat")),
        _float(home.get("lon")),
        _float(home.get("radius_m"), 150.0),
    ):
        return "home"
    if in_zone(
        point.lat,
        point.lon,
        _float(work.get("lat")),
        _float(work.get("lon")),
        _float(work.get("radius_m"), 200.0),
    ):
        return "work"
    return "other"


def _float(value: object, default: float | None = None) -> float | None:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def normalize_window(
    start: datetime | None,
    end: datetime | None,
    fallback: datetime,
) -> tuple[datetime, datetime]:
    s = start or fallback
    e = end or fallback
    if e < s:
        s, e = e, s
    return s, e
