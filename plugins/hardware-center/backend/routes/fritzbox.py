import asyncio

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi import File, UploadFile, Query

from app.core.limiting import limiter, rate_limits
from app.core.security import decode_token
from app.core.settings import settings, read_secret_file
from app.models.auth import Role
from app.services.fritzbox_callmonitor import (
    list_calls,
    list_phonebook,
    lookup_phonebook,
    recent_calls_for_stream,
    sync_phonebook,
)
from app.services.fritzbox_service import (
    cleanup_retention,
    get_guest_wlan_credentials,
    get_devices_filtered,
    get_dsl,
    get_guest_wlan,
    get_overview,
    get_status,
    get_traffic,
    get_wlan,
    get_wps_status,
    set_guest_wlan,
    start_wps,
    simulate_scan,
)
from app.services.fritzbox_smarthome import list_smarthome_devices, refresh_smarthome_devices
from app.services.fritzbox_dvb import fetch_dvb_m3u
from app.services.fritzbox_nas_ftp import download_file, list_dir, upload_file

router = APIRouter(prefix="/api/fritzbox", tags=["fritzbox"])

_ROLE_RANK = {
    Role.readonly: 1,
    Role.user: 2,
    Role.admin: 3,
    Role.service: 4,
}

_READ_TIMEOUT_S = 10.0


async def _run_sync_with_timeout(func, *args, timeout_s: float = _READ_TIMEOUT_S):
    try:
        return await asyncio.wait_for(run_in_threadpool(func, *args), timeout=timeout_s)
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail=f"FritzBox upstream timeout in {func.__name__}") from exc


def _authorize(request: Request, required_role: Role) -> str:
    if settings.environment.lower() == "dev" or settings.auth_disabled:
        return "dev-user"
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
    return user.sub


def _authorize_sse(request: Request) -> str:
    # SSE muss explizit mit Token abgesichert sein.
    if settings.auth_disabled:
        return "dev-user"
    auth = request.headers.get("authorization", "")
    token = ""
    if auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1].strip()
    else:
        token = str(request.cookies.get("bohub_access_token", "")).strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated for SSE")
    user = decode_token(token)
    if _ROLE_RANK[user.role] < _ROLE_RANK[Role.readonly]:
        raise HTTPException(status_code=403, detail="Insufficient role")
    return user.sub


@router.get("/status")
@limiter.limit(rate_limits.read_endpoints)
async def status(request: Request) -> dict:
    _authorize(request, Role.readonly)
    status_data = await _run_sync_with_timeout(get_status)
    return status_data.model_dump()


@router.get("/overview")
@limiter.limit(rate_limits.read_endpoints)
async def overview(request: Request) -> dict:
    _authorize(request, Role.readonly)
    try:
        overview_data = await _run_sync_with_timeout(get_overview, timeout_s=12.0)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"FritzBox overview failed: {exc}") from exc
    return overview_data.model_dump()


@router.get("/devices")
@limiter.limit(rate_limits.read_endpoints)
async def devices(request: Request, active_only: bool = False, limit: int = 200) -> dict:
    _authorize(request, Role.readonly)
    items = await _run_sync_with_timeout(get_devices_filtered, limit, active_only, timeout_s=12.0)
    return {"count": len(items), "devices": [item.model_dump() for item in items]}


@router.get("/wlan")
@limiter.limit(rate_limits.read_endpoints)
async def wlan(request: Request) -> dict:
    _authorize(request, Role.readonly)
    try:
        items = await run_in_threadpool(get_wlan)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"FritzBox WLAN failed: {exc}") from exc
    return {"count": len(items), "networks": [item.model_dump() for item in items]}


@router.get("/traffic")
@limiter.limit(rate_limits.read_endpoints)
async def traffic(request: Request) -> dict:
    _authorize(request, Role.readonly)
    traffic_data = await _run_sync_with_timeout(get_traffic)
    return traffic_data.model_dump()


@router.get("/dsl")
@limiter.limit(rate_limits.read_endpoints)
async def dsl(request: Request) -> dict:
    _authorize(request, Role.readonly)
    dsl_data = await _run_sync_with_timeout(get_dsl)
    return dsl_data.model_dump()


@router.get("/calls")
@limiter.limit(rate_limits.read_endpoints)
async def calls(request: Request, limit: int = 50, reveal: bool = False) -> dict:
    # Cleartext numbers only for admin (or dev).
    required_role = Role.admin if reveal else Role.readonly
    _authorize(request, required_role)
    items = list_calls(limit=max(1, min(limit, 500)), reveal_numbers=reveal)
    return {"count": len(items), "calls": [item.model_dump() for item in items]}


@router.get("/calls/live")
@limiter.limit(rate_limits.read_endpoints)
@router.get("/calls/live", response_class=StreamingResponse)
async def calls_live(request: Request):
    _authorize_sse(request)

    async def event_stream():
        seed = recent_calls_for_stream(limit=5)
        if not seed:
            seed = list_calls(limit=1)
        for item in seed:
            payload = item.model_dump_json()
            yield f"event: call\ndata: {payload}\n\n"
            await asyncio.sleep(0.05)
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/smarthome")
@limiter.limit(rate_limits.read_endpoints)
async def smarthome(request: Request) -> dict:
    _authorize(request, Role.readonly)
    items = await _run_sync_with_timeout(list_smarthome_devices, timeout_s=12.0)
    return {"count": len(items), "devices": [item.model_dump() for item in items]}


@router.post("/smarthome/refresh")
@limiter.limit(rate_limits.write_endpoints)
async def smarthome_refresh(request: Request) -> dict:
    _authorize(request, Role.admin)
    try:
        items = refresh_smarthome_devices()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Smarthome refresh failed: {exc}") from exc
    return {"count": len(items), "devices": [item.model_dump() for item in items]}


@router.get("/phonebook")
@limiter.limit(rate_limits.read_endpoints)
async def phonebook(request: Request) -> dict:
    _authorize(request, Role.readonly)
    entries = list_phonebook()
    return {"count": len(entries), "entries": [item.model_dump() for item in entries]}


@router.get("/phonebook/lookup")
@limiter.limit(rate_limits.read_endpoints)
async def phonebook_lookup(request: Request, number: str) -> dict:
    _authorize(request, Role.readonly)
    item = lookup_phonebook(number)
    return {"found": item is not None, "entry": item.model_dump() if item else None}


@router.post("/phonebook/sync")
@limiter.limit(rate_limits.write_endpoints)
async def phonebook_sync(request: Request, payload: list[dict] = Body(...)) -> dict:
    _authorize(request, Role.admin)
    synced = sync_phonebook(entries=payload)
    return {"count": len(synced), "entries": [item.model_dump() for item in synced]}


@router.get("/guest-wlan")
@limiter.limit(rate_limits.read_endpoints)
async def guest_wlan(request: Request) -> dict:
    _authorize(request, Role.readonly)
    try:
        guest_data = await _run_sync_with_timeout(get_guest_wlan, timeout_s=12.0)
        return guest_data.model_dump()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Guest WLAN read failed: {exc}") from exc


@router.get("/guest-wlan/credentials")
@limiter.limit(rate_limits.read_endpoints)
async def guest_wlan_credentials(request: Request) -> dict:
    """
    Liefert SSID + Passwort fuer das Gast-WLAN (nur admin in prod).
    Passwort kommt aus der Secret-Datei, nie aus YAML-Klartext.
    """
    _authorize(request, Role.admin)
    creds = await _run_sync_with_timeout(get_guest_wlan_credentials, timeout_s=12.0)
    return creds


@router.post("/guest-wlan/toggle")
@limiter.limit(rate_limits.write_endpoints)
async def guest_wlan_toggle(request: Request, enabled: bool = Body(..., embed=True)) -> dict:
    user = _authorize(request, Role.admin)
    try:
        state = set_guest_wlan(enabled=enabled, changed_by=user)
        return state.model_dump()
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                f"Guest WLAN toggle failed: {exc}. "
                "Check FritzBox username/password secret and that TR-064 access is enabled "
                "(FritzOS: System -> FRITZ!Box-Benutzer -> Berechtigungen/Zugang fuer Anwendungen)."
            ),
        ) from exc


@router.post("/scan")
@limiter.limit(rate_limits.write_endpoints)
async def scan(request: Request) -> dict:
    _authorize(request, Role.admin)
    info = simulate_scan()
    retention = cleanup_retention()
    return {"scan": info, "retention": retention}


@router.get("/wps")
@limiter.limit(rate_limits.read_endpoints)
async def wps_status(request: Request) -> dict:
    _authorize(request, Role.readonly)
    try:
        return await _run_sync_with_timeout(get_wps_status, timeout_s=12.0)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"WPS status failed: {exc}") from exc


@router.post("/wps/start")
@limiter.limit(rate_limits.write_endpoints)
async def wps_start(request: Request, duration_seconds: int = Body(default=120, embed=True)) -> dict:
    user = _authorize(request, Role.admin)
    try:
        return start_wps(changed_by=user, duration_seconds=duration_seconds)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                f"WPS start failed: {exc}. "
                "Check TR-064 app permissions for this FRITZ!Box user."
            ),
        ) from exc


@router.get("/dvb-c/m3u")
@limiter.limit(rate_limits.read_endpoints)
async def dvb_c_m3u(request: Request, kind: str | None = Query(default=None)) -> StreamingResponse:
    _authorize(request, Role.readonly)
    try:
        content = fetch_dvb_m3u(kind=kind)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"DVB-C M3U fetch failed: {exc}") from exc

    suffix = str(kind or "").strip().lower()
    filename = f"fritz-dvb-c-{suffix}.m3u" if suffix in {"sd", "hd", "radio"} else "fritz-dvb-c.m3u"
    headers = {"content-disposition": f'attachment; filename="{filename}"'}
    return StreamingResponse(iter([content]), media_type="audio/x-mpegurl", headers=headers)


@router.get("/nas/ftp/list")
@limiter.limit(rate_limits.read_endpoints)
async def nas_ftp_list(request: Request, path: str = Query(default="/")) -> dict:
    _authorize(request, Role.admin)
    try:
        entries = list_dir(path=path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"FTP list failed: {exc}") from exc
    return {"path": path, "count": len(entries), "entries": entries}


@router.get("/nas/ftp/download")
@limiter.limit(rate_limits.read_endpoints)
async def nas_ftp_download(request: Request, path: str) -> StreamingResponse:
    _authorize(request, Role.admin)
    try:
        filename, iterator = download_file(path=path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"FTP download failed: {exc}") from exc
    headers = {"content-disposition": f'attachment; filename="{filename}"'}
    return StreamingResponse(iterator, media_type="application/octet-stream", headers=headers)


@router.post("/nas/ftp/upload")
@limiter.limit(rate_limits.write_endpoints)
async def nas_ftp_upload(
    request: Request,
    dest_dir: str = Query(default="/"),
    file: UploadFile = File(...),
) -> dict:
    _authorize(request, Role.admin)
    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File too large (max 50 MiB)")
    try:
        return upload_file(dest_dir=dest_dir, filename=file.filename or "upload.bin", content=content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"FTP upload failed: {exc}") from exc
