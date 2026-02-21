"""DSM Monitoring API Router."""

import asyncio
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from app.core.limiting import limiter, rate_limits
from app.core.scheduler import scheduler
from app.core.security import decode_token
from app.core.settings import settings
from app.models.auth import Role
from app.models.dsm import DsmCertificate, DsmDustAnalysis, DsmFanReading, DsmOverview, DsmTemperature
from app.services.data_store import read_snapshot, snapshot_age_seconds
from app.services.dsm_alert_service import (
    acknowledge_alert,
    evaluate_all_alerts,
    get_active_alerts,
    get_alert_summary,
)
from app.services.dsm_dust_analyzer import analyze_dust, get_dust_summary
from app.services.dsm_log_parser import explain_log_text, read_logs
from app.services.dsm_monitor import (
    get_docker_overview,
    get_ports_overview,
    get_fan_history,
    get_hardware_overview,
    get_webapi_catalog_summary,
    get_webapi_catalog_view,
    get_source_insights,
    set_fan_mode,
    get_temperature_history,
    read_fans,
    read_temperatures,
)
from app.services.dsm_ssl_monitor import get_expiring_certificates, list_certificates

router = APIRouter(prefix="/api/dsm", tags=["dsm"])

_ROLE_RANK = {
    Role.readonly: 1,
    Role.user: 2,
    Role.admin: 3,
    Role.service: 4,
}

_READ_TIMEOUT_S = 10.0


async def _safe_sync(func, *args, timeout_s: float = _READ_TIMEOUT_S):
    try:
        return await asyncio.wait_for(run_in_threadpool(func, *args), timeout=timeout_s)
    except Exception:
        return None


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


def _snapshot_list(snapshot: dict | None, key: str) -> list[dict]:
    if not isinstance(snapshot, dict):
        return []
    value = snapshot.get(key)
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if key == "certificates" and isinstance(snapshot.get("certificates"), list):
        return [item for item in snapshot["certificates"] if isinstance(item, dict)]
    return []


def _snapshot_dust(snapshot: dict | None) -> dict | None:
    if not isinstance(snapshot, dict):
        return None
    if snapshot.get("available") is False:
        return None
    return snapshot


@router.get("/overview")
@limiter.limit(rate_limits.read_endpoints)
async def get_overview(request: Request) -> dict:
    """Get complete DSM monitoring snapshot (public, readonly)."""
    # Kein Auth noetig - nur Lesezugriff auf Hardware-Monitoring

    hw_snap = read_snapshot("dsm_hardware")
    cert_snap = read_snapshot("dsm_certificates")
    logs_snap = read_snapshot("dsm_logs")
    dust_snap = read_snapshot("dsm_dust")
    src_snap = read_snapshot("dsm_sources")
    hw_age = snapshot_age_seconds("dsm_hardware")

    if isinstance(hw_snap, dict) and hw_age is not None and hw_age < 120:
        certificates_payload = _snapshot_list(cert_snap, "certificates")
        logs_payload = _snapshot_list(logs_snap, "logs")
        dust_payload = _snapshot_dust(dust_snap)

        alerts_payload: list[dict] = []
        try:
            temperatures = [DsmTemperature(**item) for item in _snapshot_list(hw_snap, "temperatures")]
            fans = [DsmFanReading(**item) for item in _snapshot_list(hw_snap, "fans")]
            certificates = [DsmCertificate(**item) for item in certificates_payload]
            dust_model = DsmDustAnalysis(**dust_payload) if isinstance(dust_payload, dict) else None
            alerts = evaluate_all_alerts(temperatures, fans, certificates, dust_model)
            alerts_payload = [item.model_dump() for item in alerts]
        except Exception:
            alerts_payload = []

        return {
            "timestamp": hw_snap.get("_collected_at", datetime.utcnow().isoformat()),
            "hardware": hw_snap,
            "certificates": certificates_payload,
            "recent_logs": logs_payload,
            "active_alerts": alerts_payload,
            "dust_analysis": dust_payload,
            "sources": src_snap if isinstance(src_snap, dict) else {},
            "_from_collector": True,
            "_snapshot_age_s": round(hw_age, 1),
        }

    # Run independent data collectors in parallel to reduce total latency.
    hardware_t = _safe_sync(get_hardware_overview, timeout_s=12.0)
    certificates_t = _safe_sync(list_certificates, timeout_s=8.0)
    logs_t = _safe_sync(read_logs, 20, timeout_s=8.0)
    dust_analysis_t = _safe_sync(analyze_dust, timeout_s=6.0)
    hardware, certificates, logs, dust_analysis = await asyncio.gather(
        hardware_t, certificates_t, logs_t, dust_analysis_t
    )

    if hardware is None:
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "hardware": {
                "temperatures": [],
                "fans": [],
                "cpu_temp_c": None,
                "system_temp_c": None,
                "hdd_temps": {},
                "smart": {},
                "hwmon": {},
                "overall_status": "info",
            },
            "certificates": [],
            "recent_logs": [],
            "active_alerts": [],
            "dust_analysis": None,
            "sources": {
                "hwmon": {"available": False, "file_count": 0, "files": []},
                "sysfs": {"fan_input_count": 0, "fan_inputs": []},
                "snmp": {
                    "enabled": False,
                    "reachable": False,
                    "host": None,
                    "fan_count": 0,
                    "fan_status_count": 0,
                    "fan_status": {},
                    "disk_temp_count": 0,
                    "disk_smart_count": 0,
                    "system_info": {},
                    "synology_system": {},
                    "disk_details": {},
                    "raid": {},
                    "interfaces": {},
                    "interface_count": 0,
                    "raid_count": 0,
                    "errors": [],
                },
                "webapi": {
                    "reachable": False,
                    "base": None,
                    "api_count": 0,
                    "hardware_apis": [],
                    "required_api_count": 0,
                    "other_api_count": 0,
                    "catalog_required": [],
                },
                "db_backup": {
                    "manual_setup_required": True,
                    "manual_setup_hint": "Auf DSM manuell im Aufgabenplaner anlegen.",
                    "manual_setup_path": "Systemsteuerung -> Aufgabenplaner -> Erstellen -> Geplante Aufgabe -> Benutzerdefiniertes Skript",
                    "manual_setup_command": "cd /volume1/docker/bohub && DATA_ROOT=/volume1/docker/bohub-data RETENTION_DAYS=14 bash ./scripts/backup_db.sh",
                    "task_detected": False,
                    "task_source": None,
                    "task_matches": [],
                    "last_runs": [],
                    "last_runs_source": "none",
                    "backup_file_count": 0,
                    "latest_backup_file": None,
                    "latest_backup_mtime": None,
                },
            },
        }

    certificates = certificates or []
    logs = logs or []
    # Run alerts + source insights in parallel (both depend on hardware).
    alerts_t = _safe_sync(
        evaluate_all_alerts,
        hardware.temperatures,
        hardware.fans,
        certificates,
        dust_analysis,
        timeout_s=4.0,
    )
    sources_t = _safe_sync(get_source_insights, hardware.hwmon, timeout_s=30.0)
    alerts, sources = await asyncio.gather(alerts_t, sources_t)
    alerts = alerts or []
    sources = sources or {}

    overview = DsmOverview(
        hardware=hardware,
        certificates=certificates,
        recent_logs=logs,
        active_alerts=alerts,
        dust_analysis=dust_analysis,
        sources=sources,
    )
    return overview.model_dump()


@router.get("/webapi/catalog")
@limiter.limit(rate_limits.read_endpoints)
async def get_webapi_catalog(
    request: Request,
    required_only: bool = True,
    q: str | None = None,
    page: int = 1,
    page_size: int = 200,
) -> dict:
    """Return DSM WebAPI catalog (required subset by default, full on demand)."""
    return await _safe_sync(
        get_webapi_catalog_view,
        required_only,
        q,
        page,
        page_size,
        timeout_s=20.0,
    ) or {
        "reachable": False,
        "error": "catalog_unavailable",
        "required_only": required_only,
        "required_total": 0,
        "other_total": 0,
        "total": 0,
        "page": page,
        "page_size": page_size,
        "items": [],
    } 


@router.get("/webapi/catalog/summary")
@limiter.limit(rate_limits.read_endpoints)
async def get_webapi_catalog_summary_view(request: Request) -> dict:
    """Return grouped summary of DSM WebAPI catalog for knowledge/LLM indexing."""
    return await _safe_sync(get_webapi_catalog_summary, False, timeout_s=20.0) or {
        "reachable": False,
        "error": "catalog_summary_unavailable",
        "api_count": 0,
        "required_api_count": 0,
        "other_api_count": 0,
        "group_count": 0,
        "groups": [],
    }


@router.get("/docker-overview")
@limiter.limit(rate_limits.read_endpoints)
async def get_docker_live_overview(request: Request) -> dict:
    """Return Docker + network ports + WebAPI connectivity summary for DSM host."""
    docker_snap = read_snapshot("dsm_docker")
    if isinstance(docker_snap, dict):
        payload = dict(docker_snap)
        payload["_from_collector"] = True
        return payload

    return await _safe_sync(get_docker_overview, timeout_s=20.0) or {
        "timestamp": datetime.utcnow().isoformat(),
        "links": {},
        "docker": {
            "count": 0,
            "running_count": 0,
            "containers": [],
            "command": "",
            "error": "docker_overview_unavailable",
        },
        "network": {"count": 0, "ports": [], "command": "", "error": "port_scan_unavailable"},
        "webapi": {"reachable": False, "api_count": 0, "required_api_count": 0, "other_api_count": 0},
    }


@router.get("/ports")
@limiter.limit(rate_limits.read_endpoints)
async def get_ports(
    request: Request,
    protocol: str | None = None,
    program: str | None = None,
    state: str | None = None,
    limit: int = 200,
) -> dict:
    """Return socket/port view with optional filters."""
    return await _safe_sync(
        get_ports_overview,
        False,
        protocol,
        program,
        state,
        limit,
        timeout_s=20.0,
    ) or {
        "timestamp": datetime.utcnow().isoformat(),
        "filters": {"protocol": protocol, "program": program, "state": state, "limit": limit},
        "source": {"command": "", "error": "ports_overview_unavailable"},
        "summary": {"socket_count": 0, "used_port_count": 0, "used_ports": [], "tcp_count": 0, "udp_count": 0},
        "sockets": [],
        "docker_ss_grep": {"command": "", "lines": [], "error": ""},
        "containerd_ss_grep": {"command": "", "lines": [], "error": ""},
        "netstat": {"command": "", "raw": ""},
    }


@router.get("/health")
@limiter.limit(rate_limits.read_endpoints)
async def health_check(request: Request) -> dict:
    """Simple health check for DSM monitoring."""
    _authorize(request, Role.readonly)
    hw_snap = read_snapshot("dsm_hardware")
    if isinstance(hw_snap, dict):
        return {
            "status": "ok",
            "cpu_temp_c": hw_snap.get("cpu_temp_c"),
            "overall_status": hw_snap.get("overall_status", "info"),
            "_from_collector": True,
        }
    try:
        hardware = get_hardware_overview()
        return {
            "status": "ok",
            "cpu_temp_c": hardware.cpu_temp_c,
            "overall_status": hardware.overall_status.value,
        }
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


@router.get("/collector/status")
@limiter.limit(rate_limits.read_endpoints)
async def get_collector_status(request: Request) -> dict:
    """Status aller Collector-Jobs + Health-Analyse."""
    health = read_snapshot("health_status")
    modules = [
        "dsm_hardware",
        "dsm_sources",
        "dsm_certificates",
        "dsm_docker",
        "dsm_logs",
        "dsm_dust",
        "fritzbox",
        "weather",
        "network_scan",
        "maintenance",
        "cve_scan",
        "selfheal",
        "expiry_check",
        "health_status",
    ]
    snapshots: dict[str, dict[str, float | bool | None]] = {}
    for module in modules:
        age = snapshot_age_seconds(module)
        snapshots[module] = {
            "available": age is not None,
            "age_seconds": round(age, 1) if age is not None else None,
        }

    return {
        "health": health or {"status": "unknown", "deltas": [], "evaluated_at": None},
        "jobs": scheduler.list_jobs(),
        "snapshots": snapshots,
    }


@router.post("/collector/{module}/refresh")
@limiter.limit(rate_limits.write_endpoints)
async def refresh_collector(request: Request, module: str) -> dict:
    """Erzwingt sofortige Aktualisierung eines Collector-Jobs."""
    _authorize(request, Role.user)
    result = await scheduler.run_now(module)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Collector '{module}' nicht gefunden")
    return {"ok": True, "module": module, "result": result}


@router.get("/temperature")
@limiter.limit(rate_limits.read_endpoints)
async def get_temperature(request: Request) -> dict:
    """Get all temperature readings."""
    _authorize(request, Role.readonly)
    hw_snap = read_snapshot("dsm_hardware")
    if isinstance(hw_snap, dict):
        return {"temperatures": _snapshot_list(hw_snap, "temperatures"), "_from_collector": True}
    temps = read_temperatures()
    return {"temperatures": [t.model_dump() for t in temps]}


@router.get("/temperature/history")
@limiter.limit(rate_limits.read_endpoints)
async def get_temp_history(request: Request) -> dict:
    """Get temperature history for trend analysis."""
    _authorize(request, Role.readonly)
    history = get_temperature_history()
    return {"history": [t.model_dump() for t in history[-500:]]}


@router.get("/fans")
@limiter.limit(rate_limits.read_endpoints)
async def get_fans(request: Request) -> dict:
    """Get all fan RPM readings."""
    _authorize(request, Role.readonly)
    hw_snap = read_snapshot("dsm_hardware")
    if isinstance(hw_snap, dict):
        return {"fans": _snapshot_list(hw_snap, "fans"), "_from_collector": True}
    fans = read_fans()
    return {"fans": [f.model_dump() for f in fans]}


@router.get("/fans/history")
@limiter.limit(rate_limits.read_endpoints)
async def get_fans_history(request: Request) -> dict:
    """Get fan RPM history for dust analysis."""
    _authorize(request, Role.readonly)
    history = get_fan_history()
    return {"history": [f.model_dump() for f in history[-500:]]}


@router.post("/fan/mode")
@limiter.limit(rate_limits.write_endpoints)
async def post_fan_mode(request: Request) -> dict:
    """Set DSM fan mode profile (leise/kuehl/voll)."""
    body = await request.json()
    mode = str(body.get("mode", "")).strip()
    dry_run = bool(body.get("dry_run", False))
    result = await _safe_sync(set_fan_mode, mode, dry_run, timeout_s=12.0)
    result = result or {"ok": False, "message": "Lueftermodus konnte nicht gesetzt werden."}
    if result.get("ok") and not dry_run:
        refresh_result = await scheduler.run_now("dsm_hardware")
        if refresh_result is not None:
            result["collector_refresh"] = refresh_result
    return result


@router.get("/hardware")
@limiter.limit(rate_limits.read_endpoints)
async def get_hardware(request: Request) -> dict:
    """Get complete hardware overview."""
    _authorize(request, Role.readonly)
    hardware = get_hardware_overview()
    return hardware.model_dump()


@router.get("/logs")
@limiter.limit(rate_limits.read_endpoints)
async def get_logs(request: Request, lines: int = 50) -> dict:
    """Get recent logs with ELI5 translations."""
    _authorize(request, Role.readonly)
    logs = read_logs(lines=min(lines, 200))
    return {"logs": [log.model_dump() for log in logs]}


@router.post("/logs/explain")
@limiter.limit(rate_limits.write_endpoints)
async def explain_logs(request: Request) -> dict:
    """Parse and explain custom log text."""
    _authorize(request, Role.user)
    body = await request.json()
    text = body.get("text", "")
    if not text:
        raise HTTPException(status_code=400, detail="No log text provided")
    entries = explain_log_text(text)
    return {"entries": [e.model_dump() for e in entries]}


@router.get("/certificates")
@limiter.limit(rate_limits.read_endpoints)
async def get_certificates(request: Request) -> dict:
    """Get all SSL certificate statuses."""
    _authorize(request, Role.readonly)
    cert_snap = read_snapshot("dsm_certificates")
    if isinstance(cert_snap, dict):
        return {"certificates": _snapshot_list(cert_snap, "certificates"), "_from_collector": True}
    certs = list_certificates()
    return {"certificates": [c.model_dump() for c in certs]}


@router.get("/certificates/expiring")
@limiter.limit(rate_limits.read_endpoints)
async def get_expiring(request: Request) -> dict:
    """Get certificates that are expiring soon."""
    _authorize(request, Role.readonly)
    certs = get_expiring_certificates()
    return {"expiring": [c.model_dump() for c in certs]}


@router.get("/dust-analysis")
@limiter.limit(rate_limits.read_endpoints)
async def get_dust_analysis(request: Request) -> dict:
    """Get dust analysis based on fan RPM trends."""
    _authorize(request, Role.readonly)
    summary = get_dust_summary()
    return summary


@router.get("/alerts")
@limiter.limit(rate_limits.read_endpoints)
async def get_alerts(request: Request) -> dict:
    """Get all active alerts."""
    _authorize(request, Role.readonly)
    alerts = get_active_alerts()
    summary = get_alert_summary()
    return {
        "summary": summary,
        "alerts": [a.model_dump() for a in alerts],
    }


@router.post("/alerts/{alert_id}/ack")
@limiter.limit(rate_limits.write_endpoints)
async def ack_alert(request: Request, alert_id: str) -> dict:
    """Acknowledge an alert."""
    _authorize(request, Role.user)
    success = acknowledge_alert(alert_id)
    if not success:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"acknowledged": True}
