"""API Health Checker – monitors BOHUB API endpoints every 30 seconds."""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from app.core.scheduler import scheduler
from app.services.audit_service import append_audit_event

logger = logging.getLogger(__name__)

_DATA_ROOT = Path(os.getenv("BOHUB_DATA_PATH", "/bohub-data"))
_LOG_FILE = _DATA_ROOT / "logs" / "api_health.log"

_SLOW_THRESHOLD_S = 2.0      # alert if response > 2 s
_DOWN_THRESHOLD_MIN = 5      # alert if down > 5 minutes
_CHECK_INTERVAL_S = 30       # scheduler interval


@dataclass
class ApiEndpoint:
    name: str
    url: str
    method: str = "GET"
    timeout_s: float = 5.0
    expected_status: int = 200
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class EndpointStatus:
    name: str
    url: str
    status: str = "unknown"          # "ok" | "slow" | "down" | "unknown"
    response_ms: float | None = None
    last_ok: datetime | None = None
    last_check: datetime | None = None
    down_since: datetime | None = None
    error: str | None = None
    alerted: bool = False


class APIHealthChecker:
    """Periodically checks registered API endpoints and alerts on issues."""

    def __init__(self) -> None:
        self._endpoints: dict[str, ApiEndpoint] = {}
        self._status: dict[str, EndpointStatus] = {}
        self._registered = False

    # ------------------------------------------------------------------
    # Endpoint registration
    # ------------------------------------------------------------------

    def register_endpoint(self, endpoint: ApiEndpoint) -> None:
        self._endpoints[endpoint.name] = endpoint
        self._status.setdefault(
            endpoint.name,
            EndpointStatus(name=endpoint.name, url=endpoint.url),
        )

    def unregister_endpoint(self, name: str) -> None:
        self._endpoints.pop(name, None)
        self._status.pop(name, None)

    # ------------------------------------------------------------------
    # Core check logic
    # ------------------------------------------------------------------

    async def _check_one(self, ep: ApiEndpoint) -> EndpointStatus:
        st = self._status.setdefault(
            ep.name, EndpointStatus(name=ep.name, url=ep.url)
        )
        now = datetime.utcnow()
        st.last_check = now

        try:
            t0 = time.perf_counter()
            async with httpx.AsyncClient(verify=False, timeout=ep.timeout_s) as client:
                resp = await client.request(ep.method, ep.url, headers=ep.headers)
            elapsed = time.perf_counter() - t0

            if resp.status_code == ep.expected_status:
                st.response_ms = elapsed * 1000
                st.error = None
                if elapsed > _SLOW_THRESHOLD_S:
                    st.status = "slow"
                    self._log_entry(ep.name, "slow", st.response_ms, None)
                    logger.warning(
                        "api_health_slow endpoint=%s elapsed_s=%.2f", ep.name, elapsed
                    )
                else:
                    st.status = "ok"
                    st.last_ok = now
                    st.down_since = None
                    st.alerted = False
            else:
                st.error = f"HTTP {resp.status_code}"
                self._handle_down(st, now)
        except Exception as exc:  # noqa: BLE001
            st.error = str(exc)
            self._handle_down(st, now)

        self._log_entry(ep.name, st.status, st.response_ms, st.error)
        return st

    def _handle_down(self, st: EndpointStatus, now: datetime) -> None:
        st.status = "down"
        if st.down_since is None:
            st.down_since = now
        down_min = (now - st.down_since).total_seconds() / 60
        if down_min >= _DOWN_THRESHOLD_MIN and not st.alerted:
            self._emit_alert(st, down_min)
            st.alerted = True

    def _emit_alert(self, st: EndpointStatus, down_min: float) -> None:
        logger.error(
            "api_health_alert endpoint=%s down_min=%.1f error=%s",
            st.name,
            down_min,
            st.error,
        )
        append_audit_event(
            event="api_health_alert",
            level="critical",
            details={
                "endpoint": st.name,
                "url": st.url,
                "down_minutes": round(down_min, 1),
                "error": st.error,
            },
            actor="health_checker",
            source="monitoring-plugin",
        )

    def _log_entry(
        self,
        name: str,
        status: str,
        response_ms: float | None,
        error: str | None,
    ) -> None:
        try:
            _LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "ts": datetime.utcnow().isoformat(timespec="seconds"),
                "endpoint": name,
                "status": status,
                "response_ms": round(response_ms, 1) if response_ms is not None else None,
                "error": error,
            }
            with _LOG_FILE.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
        except OSError as exc:
            logger.debug("health_checker: cannot write log: %s", exc)

    # ------------------------------------------------------------------
    # Scheduler job
    # ------------------------------------------------------------------

    async def check_all_apis(self) -> dict[str, Any]:
        """Run health checks for all registered endpoints. Called by scheduler."""
        results: dict[str, Any] = {}
        for name, ep in list(self._endpoints.items()):
            st = await self._check_one(ep)
            results[name] = {
                "status": st.status,
                "response_ms": round(st.response_ms, 1) if st.response_ms else None,
                "error": st.error,
                "down_since": st.down_since.isoformat() if st.down_since else None,
            }
        return results

    def start(self) -> None:
        """Register the health-check job with the global scheduler."""
        if self._registered:
            return
        scheduler.register(
            name="monitoring.api_health_check",
            interval_seconds=_CHECK_INTERVAL_S,
            handler=self.check_all_apis,
        )
        self._registered = True
        logger.info(
            "api_health_checker: scheduler job registered (every %ds)", _CHECK_INTERVAL_S
        )

    def stop(self) -> None:
        """Unregister the health-check job."""
        if self._registered:
            scheduler.unregister("monitoring.api_health_check")
            self._registered = False

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------

    def get_dashboard(self) -> dict[str, Any]:
        """Return current status snapshot for the monitoring dashboard."""
        now = datetime.utcnow()
        statuses = []
        for name, st in self._status.items():
            ep = self._endpoints.get(name)
            statuses.append(
                {
                    "name": name,
                    "url": ep.url if ep else st.url,
                    "status": st.status,
                    "response_ms": round(st.response_ms, 1)
                    if st.response_ms is not None
                    else None,
                    "last_ok": st.last_ok.isoformat() if st.last_ok else None,
                    "last_check": st.last_check.isoformat() if st.last_check else None,
                    "down_since": st.down_since.isoformat() if st.down_since else None,
                    "error": st.error,
                }
            )

        overall = "ok"
        if any(s["status"] == "down" for s in statuses):
            overall = "down"
        elif any(s["status"] == "slow" for s in statuses):
            overall = "slow"
        elif all(s["status"] == "unknown" for s in statuses):
            overall = "unknown"

        return {
            "overall": overall,
            "checked_at": now.isoformat(timespec="seconds"),
            "endpoints": statuses,
            "total": len(statuses),
            "down_count": sum(1 for s in statuses if s["status"] == "down"),
            "slow_count": sum(1 for s in statuses if s["status"] == "slow"),
        }


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

health_checker = APIHealthChecker()


def _base_url() -> str:
    return os.getenv("BOHUB_API_HOST", "http://localhost:8000").rstrip("/")


def register_default_endpoints() -> None:
    """Register BOHUB's own core API endpoints for self-health monitoring."""
    base = _base_url()
    defaults = [
        ApiEndpoint("bohub.health", f"{base}/health"),
        ApiEndpoint("bohub.api.events", f"{base}/api/events?limit=1"),
        ApiEndpoint("bohub.api.settings", f"{base}/api/settings"),
        ApiEndpoint("bohub.api.system_status", f"{base}/api/system-status"),
    ]
    for ep in defaults:
        health_checker.register_endpoint(ep)
