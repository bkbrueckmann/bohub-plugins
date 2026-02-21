import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.baseline_manager import detect_drift, set_baseline
from app.services.network_scanner import run_network_scan

router = APIRouter(prefix="/api/network", tags=["network"])


@router.post("/scan")
@limiter.limit(rate_limits.write_endpoints)
async def scan_network(
    request: Request,
    _user=Depends(require_role(Role.admin)),
) -> dict:
    hosts = run_network_scan()
    baselines = set_baseline(hosts)
    return {
        "total_hosts": len(hosts),
        "hosts": [host.model_dump() for host in hosts],
        "baselines": [baseline.model_dump() for baseline in baselines],
    }


@router.get("/drift")
@limiter.limit(rate_limits.read_endpoints)
async def get_drift(
    request: Request,
    _user=Depends(require_role(Role.readonly)),
) -> dict:
    hosts = run_network_scan()
    drifts = detect_drift(hosts)
    return {"total": len(drifts), "drifts": drifts}


@router.get("/public-ip")
@limiter.limit(rate_limits.read_endpoints)
async def public_ip(request: Request) -> dict:
    """Proxy for public IP info.

    Browser-side fetch to ipapi can be flaky due to CORS/CSP; serving it via backend is more robust.
    """
    providers = (
        ("ipapi", "https://ipapi.co/json/"),
        ("ipwhois", "https://ipwho.is/"),
        ("ipify", "https://api.ipify.org?format=json"),
    )

    last_error: str | None = None
    async with httpx.AsyncClient(timeout=10.0) as client:
        for name, url in providers:
            try:
                response = await client.get(url)
                if response.status_code >= 400:
                    last_error = f"{name} HTTP {response.status_code}"
                    continue
                payload = response.json() if response.content else {}

                if name == "ipwhois":
                    return {
                        "ip": payload.get("ip"),
                        "org": (payload.get("connection") or {}).get("org"),
                        "city": payload.get("city"),
                        "country_name": payload.get("country"),
                    }

                if name == "ipify":
                    return {
                        "ip": payload.get("ip"),
                        "org": None,
                        "city": None,
                        "country_name": None,
                    }

                return {
                    "ip": payload.get("ip"),
                    "org": payload.get("org"),
                    "city": payload.get("city"),
                    "country_name": payload.get("country_name"),
                }
            except httpx.HTTPError as exc:
                last_error = f"{name} error: {exc}"
                continue

    raise HTTPException(status_code=502, detail=f"Public IP lookup failed: {last_error or 'unknown error'}")
