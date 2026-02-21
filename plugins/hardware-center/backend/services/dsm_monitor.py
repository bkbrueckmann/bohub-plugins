"""DSM Hardware Monitor - Temperature and Fan monitoring via SSH."""

from __future__ import annotations

import json
import random
import re
import shlex
import subprocess
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from app.core.settings import read_secret_file
from app.models.dsm import (
    DsmAlertLevel,
    DsmFanReading,
    DsmHardwareOverview,
    DsmTemperature,
)
from app.services.settings_service import get_settings

_TEMPERATURE_HISTORY: deque[DsmTemperature] = deque(maxlen=10000)
_FAN_HISTORY: deque[DsmFanReading] = deque(maxlen=10000)
_WEBAPI_CACHE: dict[str, Any] = {"ts": 0.0, "payload": None}
_WEBAPI_CACHE_TTL_S = 600
_REQUIRED_WEBAPI_PREFIXES: tuple[str, ...] = (
    "SYNO.API.Auth",
    "SYNO.API.Info",
    "SYNO.FileStation.",
    "SYNO.Core.System",
    "SYNO.Core.Hardware.",
    "SYNO.Core.Certificate",
    "SYNO.Core.CurrentConnection",
)
_API_GROUP_HINTS: tuple[tuple[str, str, str], ...] = (
    ("SYNO.API.Auth", "Authentifizierung", "Login, Session und Zugriffstokens"),
    ("SYNO.API.Info", "API-Katalog", "Discovery aller verfuegbaren DSM-APIs"),
    ("SYNO.FileStation.", "Dateiverwaltung", "Dateien, Ordner, Freigaben und Upload/Download"),
    ("SYNO.Core.System", "Systemstatus", "Allgemeine DSM-Systeminformationen"),
    ("SYNO.Core.Hardware.", "Hardware", "Temperaturen, Sensoren und Hardware-Zustand"),
    ("SYNO.Core.Certificate", "Zertifikate", "SSL/TLS-Zertifikate und Zuordnungen"),
    ("SYNO.Core.CurrentConnection", "Verbindungen", "Aktuelle Sitzungen und Verbindungslage"),
    ("SYNO.Storage.", "Speicher", "Pools, Volumes, Disks und SMART"),
    ("SYNO.Core.FileServ.", "Dateidienste", "SMB/NFS/FTP-Dienstkonfiguration"),
    ("SYNO.Core.Security", "Sicherheit", "Sicherheits- und Schutzfunktionen"),
)
_DB_BACKUP_LOG_CANDIDATES: tuple[Path, ...] = (
    Path("/app/logs/db-backup-cron.log"),
    Path("/volume1/docker/bohub-data/logs/db-backup-cron.log"),
)
_DB_BACKUP_DIR_CANDIDATES: tuple[Path, ...] = (
    Path("/app/backups/db"),
    Path("/volume1/docker/bohub-data/backups/db"),
)
_DB_BACKUP_STATUS_CANDIDATES: tuple[Path, ...] = (
    Path("/app/backups/db/last_backup_status.json"),
    Path("/volume1/docker/bohub-data/backups/db/last_backup_status.json"),
)
_WEBAPI_AUTH_RETRY_ERROR_CODES: set[int] = {105, 106, 107, 119, 402}
_DOCKER_API_PRIORITY: tuple[str, ...] = (
    "SYNO.Docker.Container",
    "SYNO.Docker.Container.List",
    "SYNO.Docker.ContainerManager.Container",
    "SYNO.Docker.Project",
    "SYNO.Docker.Image",
    "SYNO.Core.Docker.Container",
    "SYNO.Core.Docker",
)
_DOCKER_API_CANDIDATE_LIMIT = 12


def _dsm_settings() -> dict[str, Any]:
    return get_settings("dsm")


def _integration_mode() -> str:
    cfg = _dsm_settings()
    return cfg.get("integration", "ssh")


def _execute_dsm_cmd(command: str, dry_run: bool = False) -> tuple[str, str]:
    mode = _integration_mode()

    if mode == "mock" or dry_run:
        return "", ""

    if mode == "local":
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.stdout, result.stderr
        except Exception as exc:
            return "", str(exc)

    # SSH mode
    try:
        from app.services.ssh_executor import execute_command

        cfg = _dsm_settings()
        host = cfg.get("host", "192.168.178.200")
        user = cfg.get("ssh_user", "bk.brueckmann")
        port = cfg.get("ssh_port", 22)
        return execute_command(host, user, port, command, dry_run)
    except Exception as exc:
        return "", str(exc)


def _mock_temperatures() -> list[DsmTemperature]:
    """Generate mock temperature data for development."""
    now = datetime.utcnow()
    return [
        DsmTemperature(
            sensor_id="thermal_zone0",
            sensor_name="CPU",
            temperature_c=42.0 + random.uniform(-2, 5),
            status=DsmAlertLevel.INFO,
            timestamp=now,
        ),
        DsmTemperature(
            sensor_id="thermal_zone1",
            sensor_name="System",
            temperature_c=38.0 + random.uniform(-2, 3),
            status=DsmAlertLevel.INFO,
            timestamp=now,
        ),
        DsmTemperature(
            sensor_id="hdd_sda",
            sensor_name="HDD sda",
            temperature_c=35.0 + random.uniform(-1, 3),
            status=DsmAlertLevel.INFO,
            timestamp=now,
        ),
        DsmTemperature(
            sensor_id="hdd_sdb",
            sensor_name="HDD sdb",
            temperature_c=36.0 + random.uniform(-1, 3),
            status=DsmAlertLevel.INFO,
            timestamp=now,
        ),
    ]


def _mock_fans() -> list[DsmFanReading]:
    """Generate mock fan data for development."""
    now = datetime.utcnow()
    return [
        DsmFanReading(
            fan_id="fan0",
            fan_name="Luefter 1",
            rpm=850 + random.randint(-50, 100),
            timestamp=now,
        ),
        DsmFanReading(
            fan_id="fan1",
            fan_name="Luefter 2",
            rpm=820 + random.randint(-50, 100),
            timestamp=now,
        ),
    ]


def _get_thresholds() -> dict[str, Any]:
    cfg = _dsm_settings()
    return cfg.get("thresholds", {})


def _evaluate_temp_status(temp_c: float, sensor_type: str) -> DsmAlertLevel:
    thresholds = _get_thresholds().get("temperature", {})
    sensor_cfg = thresholds.get(sensor_type, thresholds.get("system", {}))
    warning = sensor_cfg.get("warning", 55)
    critical = sensor_cfg.get("critical", 70)

    if temp_c >= critical:
        return DsmAlertLevel.CRITICAL
    if temp_c >= warning:
        return DsmAlertLevel.WARNING
    return DsmAlertLevel.INFO


def _iter_numeric_entries(data: Any, prefix: str = "") -> list[tuple[str, float]]:
    entries: list[tuple[str, float]] = []
    if isinstance(data, dict):
        for key, value in data.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            entries.extend(_iter_numeric_entries(value, child_prefix))
        return entries
    if isinstance(data, list):
        for idx, value in enumerate(data):
            child_prefix = f"{prefix}[{idx}]"
            entries.extend(_iter_numeric_entries(value, child_prefix))
        return entries
    if isinstance(data, (int, float)) and prefix:
        entries.append((prefix, float(data)))
    if isinstance(data, str) and prefix:
        match = re.search(r"(-?\d+(?:\.\d+)?)", data)
        if match:
            try:
                entries.append((prefix, float(match.group(1))))
            except ValueError:
                pass
    return entries


def _normalize_temperature_value(value: float) -> float | None:
    if value < -50:
        return None
    if value > 10000:
        return value / 1000.0
    if value > 200:
        return value / 10.0
    if value > 150:
        return None
    return value


def _read_hwmon_snapshot(dry_run: bool = False) -> dict[str, dict[str, float]]:
    if _integration_mode() == "mock":
        return {}

    snapshot: dict[str, dict[str, float]] = {}
    files_stdout = ""
    for command in (
        "find /run/hwmon /var/run/hwmon -maxdepth 2 -type f 2>/dev/null",
        "sudo find /run/hwmon /var/run/hwmon -maxdepth 2 -type f 2>/dev/null",
    ):
        files_stdout, _ = _execute_dsm_cmd(command, dry_run)
        if files_stdout.strip():
            break

    paths = [line.strip() for line in files_stdout.splitlines() if line.strip()]
    for path in paths:
        cat_commands = (f"cat {path}", f"sudo cat {path}")
        content = ""
        for command in cat_commands:
            content, _ = _execute_dsm_cmd(command, dry_run)
            if content.strip():
                break
        if not content.strip():
            continue

        parsed: Any = None
        try:
            parsed = json.loads(content)
        except Exception:
            # Fallback for plain-text status files (e.g. "fan1=1234").
            text_entries: dict[str, float] = {}
            for raw_line in content.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                key_match = re.match(r"^([A-Za-z0-9_.:/-]+)\s*[:=]\s*(-?\d+(?:\.\d+)?)$", line)
                if key_match:
                    try:
                        text_entries[key_match.group(1)] = float(key_match.group(2))
                    except ValueError:
                        continue
            if text_entries:
                parsed = text_entries
            else:
                match = re.search(r"(-?\d+(?:\.\d+)?)", content)
                if match:
                    parsed = {"value": float(match.group(1))}

        if parsed is None:
            continue

        entries = _iter_numeric_entries(parsed)
        if not entries:
            continue

        key = Path(path).stem
        snapshot[key] = {entry_key: entry_value for entry_key, entry_value in entries}

    return snapshot


def _trim_probe_output(text: str, max_len: int = 1200) -> str:
    normalized = (text or "").strip()
    if len(normalized) <= max_len:
        return normalized
    return normalized[:max_len] + "...(truncated)"


def _webapi_cfg() -> dict[str, Any]:
    cfg = _dsm_settings()
    webapi = cfg.get("webapi", {})
    return webapi if isinstance(webapi, dict) else {}


def _webapi_base_url() -> str:
    webapi = _webapi_cfg()
    explicit = str(webapi.get("base_url", "")).strip()
    if explicit:
        return explicit.rstrip("/")

    host = str(_dsm_settings().get("host", "")).strip() or "192.168.178.200"
    if host.startswith("http://") or host.startswith("https://"):
        return host.rstrip("/")
    return f"https://{host}:5001"


def _webapi_base_candidates() -> list[str]:
    primary = _webapi_base_url().rstrip("/")
    cfg_host = str(_dsm_settings().get("host", "")).strip()
    candidates = [primary]

    if cfg_host and not cfg_host.startswith(("http://", "https://")):
        candidates.append(f"https://{cfg_host}:5001")
        candidates.append(f"http://{cfg_host}:5000")

    # Common Docker-to-host candidates on NAS deployments.
    candidates.extend(
        [
            "https://192.168.178.200:5001",
            "http://192.168.178.200:5000",
            "https://nas-host:5001",
            "http://nas-host:5000",
        ]
    )

    # Deduplicate while preserving order.
    seen: set[str] = set()
    deduped: list[str] = []
    for base in candidates:
        cleaned = base.rstrip("/")
        if cleaned in seen:
            continue
        seen.add(cleaned)
        deduped.append(cleaned)
    return deduped


def _webapi_timeout() -> float:
    webapi = _webapi_cfg()
    timeout_val = webapi.get("timeout_seconds", 8)
    try:
        timeout_s = float(timeout_val)
    except (TypeError, ValueError):
        timeout_s = 8.0
    return max(2.0, min(timeout_s, 20.0))


def _webapi_verify_ssl() -> bool:
    webapi = _webapi_cfg()
    return bool(webapi.get("verify_ssl", False))


def _nas_host_for_links() -> str:
    cfg_host = str(_dsm_settings().get("host", "")).strip()
    if cfg_host and not cfg_host.startswith(("http://", "https://")):
        return cfg_host
    parsed = urlparse(_webapi_base_url())
    return parsed.hostname or "192.168.178.200"


def _dsm_ui_links() -> dict[str, str]:
    cfg = _dsm_settings()
    links = cfg.get("ui_links", {})
    links = links if isinstance(links, dict) else {}
    host = _nas_host_for_links()
    return {
        "container_manager_url": str(links.get("container_manager_url") or f"https://{host}:5001"),
        "portainer_url": str(links.get("portainer_url") or f"https://{host}:9443/#!/auth"),
    }


def _portainer_cfg() -> dict[str, Any]:
    cfg = _dsm_settings()
    portainer = cfg.get("portainer", {})
    return portainer if isinstance(portainer, dict) else {}


def _normalize_base_url(raw_url: str) -> str:
    value = (raw_url or "").strip()
    if not value:
        return ""
    parsed = urlparse(value)
    if not parsed.scheme and not parsed.netloc:
        value = f"https://{value.lstrip('/')}"
        parsed = urlparse(value)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc or parsed.path
    return f"{scheme}://{netloc}".rstrip("/")


def _portainer_base_url() -> str:
    cfg = _portainer_cfg()
    explicit = _normalize_base_url(str(cfg.get("base_url", "")).strip())
    if explicit:
        return explicit
    return _normalize_base_url(_dsm_ui_links().get("portainer_url", ""))


def _portainer_base_candidates() -> list[str]:
    cfg = _portainer_cfg()
    explicit = _normalize_base_url(str(cfg.get("base_url", "")).strip())
    link_base = _normalize_base_url(_dsm_ui_links().get("portainer_url", ""))
    host = _nas_host_for_links()
    candidates: list[str] = []
    for item in (
        explicit,
        link_base,
        f"https://{host}:9443",
        "https://nas-host:9443",
        "https://192.168.178.200:9443",
    ):
        if item:
            candidates.append(item.rstrip("/"))
    deduped: list[str] = []
    seen: set[str] = set()
    for item in candidates:
        if item in seen:
            continue
        seen.add(item)
        deduped.append(item)
    return deduped


def _portainer_enabled() -> bool:
    cfg = _portainer_cfg()
    return bool(cfg.get("enabled", True))


def _portainer_verify_ssl() -> bool:
    cfg = _portainer_cfg()
    return bool(cfg.get("verify_ssl", False))


def _portainer_timeout() -> float:
    cfg = _portainer_cfg()
    raw = cfg.get("timeout_seconds", 8)
    try:
        timeout_s = float(raw)
    except (TypeError, ValueError):
        timeout_s = 8.0
    return max(2.0, min(timeout_s, 20.0))


def _portainer_api_key() -> str:
    cfg = _portainer_cfg()
    secret_path = str(cfg.get("api_key_secret", "/run/secrets/portainer_api_key")).strip()
    if not secret_path:
        return ""
    return (read_secret_file(secret_path) or "").strip()


def _portainer_target_endpoint_id() -> int | None:
    cfg = _portainer_cfg()
    raw = cfg.get("endpoint_id")
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any, default: int | None = None) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _webapi_credentials() -> tuple[str, str]:
    webapi = _webapi_cfg()
    username = str(webapi.get("username", "")).strip()
    password = ""
    secret_path = str(webapi.get("password_secret", "")).strip()
    if secret_path:
        password = read_secret_file(secret_path) or ""
    password = password.strip()
    return username, password


def _webapi_error_code(payload: Any) -> int | None:
    if not isinstance(payload, dict):
        return None
    error_obj = payload.get("error")
    if not isinstance(error_obj, dict):
        return None
    raw_code = error_obj.get("code")
    try:
        return int(raw_code)
    except (TypeError, ValueError):
        return None


def _webapi_call(
    client: httpx.Client,
    *,
    base: str,
    path: str,
    params: dict[str, Any],
) -> tuple[dict[str, Any], int, str, str]:
    clean_path = (path or "entry.cgi").lstrip("/")
    url = f"{base}/webapi/{clean_path}"
    try:
        response = client.get(url, params=params)
        payload: Any = response.json() if response.text else {}
        if not isinstance(payload, dict):
            payload = {}
        return payload, int(response.status_code), url, ""
    except Exception as exc:
        return {}, 0, url, str(exc)


def _webapi_login(client: httpx.Client, base: str) -> tuple[str, str]:
    username, password = _webapi_credentials()
    if not username or not password:
        return "", "webapi_credentials_missing"

    for version in (7, 6, 3, 2):
        params = {
            "api": "SYNO.API.Auth",
            "version": version,
            "method": "login",
            "account": username,
            "passwd": password,
            "session": "BohubDocker",
            "format": "sid",
        }
        for auth_path in ("entry.cgi", "auth.cgi"):
            payload, _status_code, _url, error = _webapi_call(
                client,
                base=base,
                path=auth_path,
                params=params,
            )
            if error:
                continue
            if payload.get("success"):
                data_obj = payload.get("data", {})
                if isinstance(data_obj, dict):
                    sid = str(data_obj.get("sid", "")).strip()
                    if sid:
                        return sid, ""
            code = _webapi_error_code(payload)
            if code is not None:
                return "", f"webapi_login_failed_code_{code}"
    return "", "webapi_login_failed"


def _docker_api_candidates(catalog: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_api: dict[str, dict[str, Any]] = {}
    for entry in catalog:
        api_name = str(entry.get("api", "")).strip()
        if not api_name:
            continue
        by_api[api_name] = entry

    ordered_names: list[str] = []
    seen_names: set[str] = set()

    def _append(name: str) -> None:
        if name in by_api and name not in seen_names:
            ordered_names.append(name)
            seen_names.add(name)

    for api_name in _DOCKER_API_PRIORITY:
        _append(api_name)

    discovered = sorted(
        [
            api_name
            for api_name in by_api
            if ("docker" in api_name.lower() or "container" in api_name.lower())
        ]
    )
    for api_name in discovered[:_DOCKER_API_CANDIDATE_LIMIT]:
        _append(api_name)

    rows: list[dict[str, Any]] = []
    for api_name in ordered_names:
        entry = by_api[api_name]
        api_lower = api_name.lower()
        methods: list[str] = []
        if "container" in api_lower:
            methods.extend(["list", "get", "status"])
        else:
            methods.extend(["list", "get"])

        methods_dedup: list[str] = []
        for method in methods:
            if method not in methods_dedup:
                methods_dedup.append(method)

        min_version_raw = entry.get("minVersion", 1)
        max_version_raw = entry.get("maxVersion", 1)
        try:
            min_version = max(1, int(min_version_raw))
        except (TypeError, ValueError):
            min_version = 1
        try:
            max_version = max(min_version, int(max_version_raw))
        except (TypeError, ValueError):
            max_version = min_version

        versions: list[int] = [max_version]
        if min_version != max_version:
            versions.append(min_version)

        rows.append(
            {
                "api": api_name,
                "path": str(entry.get("path", "entry.cgi") or "entry.cgi"),
                "methods": methods_dedup,
                "versions": versions,
            }
        )

    return rows


def _looks_like_container_row(row: dict[str, Any]) -> bool:
    keys = {str(key).lower() for key in row.keys()}
    has_name = any(
        token in keys for token in ("name", "container_name", "container", "container_id", "id")
    )
    has_state = any(
        token in keys for token in ("status", "state", "container_status", "running", "is_running")
    )
    has_image = any(token in keys for token in ("image", "image_name", "repository"))
    return has_name and (has_state or has_image)


def _find_container_rows(payload_data: Any) -> tuple[list[dict[str, Any]], bool]:
    # Fast path for common keys with [] values (valid "no containers" signal).
    if isinstance(payload_data, dict):
        for key, value in payload_data.items():
            key_l = str(key).lower()
            if "container" in key_l and isinstance(value, list):
                if not value:
                    return [], True
                dict_rows = [item for item in value if isinstance(item, dict)]
                if dict_rows and any(_looks_like_container_row(item) for item in dict_rows):
                    return dict_rows, True

    queue: list[tuple[Any, int]] = [(payload_data, 0)]
    while queue:
        current, depth = queue.pop(0)
        if depth > 5:
            continue
        if isinstance(current, list):
            dict_rows = [item for item in current if isinstance(item, dict)]
            if dict_rows and any(_looks_like_container_row(item) for item in dict_rows):
                return dict_rows, True
            for child in current[:25]:
                queue.append((child, depth + 1))
            continue
        if isinstance(current, dict):
            for child in current.values():
                queue.append((child, depth + 1))

    return [], False


def _get_row_value(row: dict[str, Any], keys: tuple[str, ...], default: Any = "") -> Any:
    for key in keys:
        if key in row:
            return row.get(key, default)

    lowered = {str(k).lower(): k for k in row.keys()}
    for key in keys:
        mapped = lowered.get(key.lower())
        if mapped is not None:
            return row.get(mapped, default)
    return default


def _stringify_ports(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        parts = [_stringify_ports(item) for item in value]
        return ", ".join([part for part in parts if part])
    if isinstance(value, dict):
        private_port = value.get("private_port") or value.get("PrivatePort")
        public_port = value.get("public_port") or value.get("PublicPort")
        if private_port is not None or public_port is not None:
            return f"{public_port or '-'}->{private_port or '-'}"
        try:
            return json.dumps(value, ensure_ascii=True)
        except Exception:
            return str(value)
    return str(value)


def _parse_webapi_container_rows(payload_data: Any) -> tuple[list[dict[str, Any]], bool]:
    rows, recognized = _find_container_rows(payload_data)
    containers: list[dict[str, Any]] = []

    for row in rows:
        name_raw = _get_row_value(
            row,
            ("name", "container_name", "container", "container_id", "id"),
            "",
        )
        image_raw = _get_row_value(row, ("image", "image_name", "repository"), "")
        status_raw = _get_row_value(row, ("status", "state", "container_status"), "")
        running_raw = _get_row_value(row, ("running", "is_running"), None)
        ports_raw = _get_row_value(
            row,
            (
                "ports",
                "port",
                "port_bindings",
                "port_mapping",
                "published_ports",
                "network",
            ),
            "",
        )

        name = str(name_raw or "").strip()
        image = str(image_raw or "").strip()
        status = str(status_raw or "").strip()
        ports = _stringify_ports(ports_raw)
        status_l = status.lower()
        if isinstance(running_raw, bool):
            running = bool(running_raw)
        else:
            running = any(
                token in status_l for token in ("up", "running", "healthy", "started")
            ) and not any(token in status_l for token in ("exited", "stopped", "dead"))

        if not name:
            candidate_id = _get_row_value(row, ("id", "container_id"), "")
            name = str(candidate_id or "").strip() or "container"

        containers.append(
            {
                "name": name,
                "image": image,
                "status": status,
                "ports": ports,
                "running": running,
            }
        )

    return containers, recognized


def _collect_docker_containers_webapi(
    dry_run: bool = False,
    webapi_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "count": 0,
        "running_count": 0,
        "containers": [],
        "command": "",
        "error": "",
        "source": "webapi",
        "api": "",
        "method": "",
        "attempts": [],
        "auth_used": False,
    }
    if dry_run:
        result["error"] = "dry_run"
        return result

    info = webapi_info if isinstance(webapi_info, dict) else _fetch_dsm_api_catalog(False)
    if not bool(info.get("reachable")):
        result["error"] = "webapi_unreachable"
        return result

    base = str(info.get("base", "")).strip()
    if not base:
        result["error"] = "webapi_base_missing"
        return result

    catalog = list(info.get("catalog", [])) if isinstance(info.get("catalog"), list) else []
    api_candidates = _docker_api_candidates(catalog)
    if not api_candidates:
        result["error"] = "docker_api_not_in_catalog"
        return result

    timeout_s = _webapi_timeout()
    verify_ssl = _webapi_verify_ssl()
    sid = ""
    login_error = ""
    login_attempted = False
    attempts: list[dict[str, Any]] = []

    with httpx.Client(timeout=timeout_s, verify=verify_ssl) as client:
        for candidate in api_candidates:
            api_name = str(candidate.get("api", "")).strip()
            path = str(candidate.get("path", "entry.cgi") or "entry.cgi")
            methods = (
                list(candidate.get("methods", []))
                if isinstance(candidate.get("methods"), list)
                else []
            )
            versions = (
                list(candidate.get("versions", []))
                if isinstance(candidate.get("versions"), list)
                else [1]
            )
            for version in versions:
                for method in methods:
                    params: dict[str, Any] = {
                        "api": api_name,
                        "version": int(version),
                        "method": str(method),
                    }
                    if sid:
                        params["_sid"] = sid

                    payload, status_code, url, call_error = _webapi_call(
                        client,
                        base=base,
                        path=path,
                        params=params,
                    )
                    error_code = _webapi_error_code(payload)
                    if call_error:
                        attempts.append(
                            {
                                "api": api_name,
                                "method": method,
                                "version": int(version),
                                "status_code": status_code,
                                "error": _trim_probe_output(call_error, 180),
                            }
                        )
                        continue

                    if payload.get("success"):
                        containers, recognized = _parse_webapi_container_rows(
                            payload.get("data", {})
                        )
                        if recognized:
                            result.update(
                                {
                                    "count": len(containers),
                                    "running_count": len(
                                        [
                                            container
                                            for container in containers
                                            if container.get("running")
                                        ]
                                    ),
                                    "containers": containers,
                                    "command": f"{path} {api_name}.{method} v{version}",
                                    "error": "",
                                    "api": api_name,
                                    "method": method,
                                    "attempts": attempts[-10:],
                                    "auth_used": bool(sid),
                                }
                            )
                            return result
                    else:
                        needs_auth_retry = not sid and error_code in _WEBAPI_AUTH_RETRY_ERROR_CODES
                        if needs_auth_retry:
                            if not login_attempted:
                                sid, login_error = _webapi_login(client, base)
                                login_attempted = True
                            if sid:
                                result["auth_used"] = True
                                params["_sid"] = sid
                                payload, status_code, url, call_error = _webapi_call(
                                    client,
                                    base=base,
                                    path=path,
                                    params=params,
                                )
                                error_code = _webapi_error_code(payload)
                                if not call_error and payload.get("success"):
                                    containers, recognized = _parse_webapi_container_rows(
                                        payload.get("data", {})
                                    )
                                    if recognized:
                                        result.update(
                                            {
                                                "count": len(containers),
                                                "running_count": len(
                                                    [
                                                        container
                                                        for container in containers
                                                        if container.get("running")
                                                    ]
                                                ),
                                                "containers": containers,
                                                "command": f"{path} {api_name}.{method} v{version}",
                                                "error": "",
                                                "api": api_name,
                                                "method": method,
                                                "attempts": attempts[-10:],
                                                "auth_used": True,
                                            }
                                        )
                                        return result
                            if login_attempted and not sid and login_error:
                                result["attempts"] = attempts[-10:]
                                result["error"] = login_error
                                return result

                    attempts.append(
                        {
                            "api": api_name,
                            "method": method,
                            "version": int(version),
                            "status_code": status_code,
                            "error_code": error_code,
                            "error": _trim_probe_output(str(payload.get("error") or ""), 180),
                            "url": url,
                        }
                    )
                    if len(attempts) > 40:
                        attempts = attempts[-40:]

    result["attempts"] = attempts[-10:]
    result["error"] = login_error or "docker_webapi_data_unavailable"
    return result


def _collect_docker_containers_portainer(dry_run: bool = False) -> dict[str, Any]:
    result: dict[str, Any] = {
        "count": 0,
        "running_count": 0,
        "containers": [],
        "command": "",
        "error": "",
        "source": "portainer_api",
        "api": "portainer",
        "method": "endpoints/{id}/docker/containers/json",
        "auth_used": False,
        "endpoint_count": 0,
        "endpoint_ids": [],
        "attempts": [],
    }
    if dry_run:
        result["error"] = "dry_run"
        return result
    if not _portainer_enabled():
        result["error"] = "portainer_disabled"
        return result

    base_candidates = _portainer_base_candidates()
    if not base_candidates:
        result["error"] = "portainer_base_missing"
        return result

    api_key = _portainer_api_key()
    if not api_key:
        result["error"] = "portainer_api_key_missing"
        return result

    timeout_s = _portainer_timeout()
    verify_ssl = _portainer_verify_ssl()
    target_endpoint_id = _portainer_target_endpoint_id()
    headers = {"X-API-Key": api_key}
    attempts: list[dict[str, Any]] = []

    def _parse_port_mapping(raw_ports: Any) -> str:
        if isinstance(raw_ports, list):
            rendered: list[str] = []
            for item in raw_ports:
                if not isinstance(item, dict):
                    continue
                private = item.get("PrivatePort")
                public = item.get("PublicPort")
                ip_addr = item.get("IP")
                protocol = str(item.get("Type", "tcp")).lower()
                if public is not None:
                    rendered.append(f"{ip_addr or '0.0.0.0'}:{public}->{private}/{protocol}")
                elif private is not None:
                    rendered.append(f"{private}/{protocol}")
            return ", ".join(rendered)
        return _stringify_ports(raw_ports)

    with httpx.Client(timeout=timeout_s, verify=verify_ssl, headers=headers) as client:
        endpoints_resp: httpx.Response | None = None
        selected_base = ""
        for base in base_candidates:
            try:
                probe = client.get(f"{base}/api/endpoints")
            except Exception as exc:
                attempts.append(
                    {
                        "base": base,
                        "phase": "endpoints",
                        "ok": False,
                        "error": _trim_probe_output(str(exc), 160),
                    }
                )
                continue
            if probe.status_code >= 400:
                attempts.append(
                    {
                        "base": base,
                        "phase": "endpoints",
                        "ok": False,
                        "status_code": probe.status_code,
                    }
                )
                continue
            endpoints_resp = probe
            selected_base = base
            attempts.append(
                {
                    "base": base,
                    "phase": "endpoints",
                    "ok": True,
                    "status_code": probe.status_code,
                }
            )
            break
        if endpoints_resp is None:
            result["attempts"] = attempts[-10:]
            result["error"] = "portainer_endpoints_unreachable"
            return result
        base = selected_base

        try:
            endpoints_payload: Any = endpoints_resp.json() if endpoints_resp.text else []
        except Exception:
            endpoints_payload = []

        endpoints: list[dict[str, Any]] = []
        if isinstance(endpoints_payload, list):
            endpoints = [item for item in endpoints_payload if isinstance(item, dict)]
        elif isinstance(endpoints_payload, dict):
            nested = endpoints_payload.get("data") or endpoints_payload.get("endpoints")
            if isinstance(nested, list):
                endpoints = [item for item in nested if isinstance(item, dict)]

        if target_endpoint_id is not None:
            filtered: list[dict[str, Any]] = []
            for item in endpoints:
                endpoint_id_val = _safe_int(item.get("Id"), None)
                if endpoint_id_val is None:
                    continue
                if endpoint_id_val == target_endpoint_id:
                    filtered.append(item)
            endpoints = filtered

        result["endpoint_count"] = len(endpoints)
        result["endpoint_ids"] = [
            endpoint_id_val
            for endpoint_id_val in (_safe_int(item.get("Id"), None) for item in endpoints)
            if endpoint_id_val is not None
        ]
        if not endpoints:
            result["error"] = "portainer_no_endpoint_found"
            return result

        all_containers: list[dict[str, Any]] = []
        success_seen = False
        for endpoint in endpoints:
            endpoint_id = endpoint.get("Id")
            try:
                endpoint_id_int = int(endpoint_id)
            except (TypeError, ValueError):
                continue

            endpoint_name = str(endpoint.get("Name", "")).strip() or f"endpoint-{endpoint_id_int}"
            url = f"{base}/api/endpoints/{endpoint_id_int}/docker/containers/json"
            try:
                resp = client.get(url, params={"all": 1})
            except Exception as exc:
                attempts.append(
                    {
                        "endpoint_id": endpoint_id_int,
                        "endpoint_name": endpoint_name,
                        "ok": False,
                        "error": _trim_probe_output(str(exc), 160),
                    }
                )
                continue

            if resp.status_code >= 400:
                attempts.append(
                    {
                        "endpoint_id": endpoint_id_int,
                        "endpoint_name": endpoint_name,
                        "ok": False,
                        "status_code": resp.status_code,
                    }
                )
                continue

            try:
                payload: Any = resp.json() if resp.text else []
            except Exception:
                payload = []

            if not isinstance(payload, list):
                attempts.append(
                    {
                        "endpoint_id": endpoint_id_int,
                        "endpoint_name": endpoint_name,
                        "ok": False,
                        "error": "invalid_json",
                    }
                )
                continue

            success_seen = True
            attempts.append(
                {
                    "endpoint_id": endpoint_id_int,
                    "endpoint_name": endpoint_name,
                    "ok": True,
                    "status_code": resp.status_code,
                    "containers": len(payload),
                }
            )

            for row in payload:
                if not isinstance(row, dict):
                    continue
                names = row.get("Names")
                if isinstance(names, list) and names:
                    name = str(names[0]).lstrip("/")
                else:
                    name = str(row.get("Name") or row.get("Id") or "").lstrip("/")
                image = str(row.get("Image", "")).strip()
                status = str(row.get("Status") or row.get("State") or "").strip()
                state = str(row.get("State", "")).strip().lower()
                running = bool(state == "running" or "up" in status.lower())
                ports = _parse_port_mapping(row.get("Ports"))
                all_containers.append(
                    {
                        "name": name,
                        "image": image,
                        "status": status,
                        "ports": ports,
                        "running": running,
                        "endpoint_id": endpoint_id_int,
                        "endpoint_name": endpoint_name,
                    }
                )

        dedup: dict[tuple[str, str, str], dict[str, Any]] = {}
        for container in all_containers:
            key = (
                str(container.get("endpoint_id", "")),
                str(container.get("name", "")),
                str(container.get("image", "")),
            )
            dedup[key] = container

        containers = list(dedup.values())
        result["attempts"] = attempts[-10:]
        result["command"] = "GET /api/endpoints/{id}/docker/containers/json?all=1"
        result["auth_used"] = True
        result["base"] = base
        if success_seen:
            result["count"] = len(containers)
            result["running_count"] = len([c for c in containers if c.get("running")])
            result["containers"] = containers
            result["error"] = ""
            return result

    result["attempts"] = attempts[-10:]
    result["error"] = "portainer_query_failed"
    return result


def _collect_docker_containers_resolved(
    dry_run: bool = False,
    webapi_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        webapi_result = _collect_docker_containers_webapi(dry_run, webapi_info)
    except Exception as exc:
        webapi_result = {
            "count": 0,
            "running_count": 0,
            "containers": [],
            "command": "",
            "error": _trim_probe_output(f"webapi_exception:{exc}", 200),
            "source": "webapi",
            "api": "",
            "method": "",
            "attempts": [],
            "auth_used": False,
        }
    if not str(webapi_result.get("error", "")).strip():
        webapi_result["source"] = "webapi"
        return webapi_result

    try:
        portainer_result = _collect_docker_containers_portainer(dry_run)
    except Exception as exc:
        portainer_result = {
            "count": 0,
            "running_count": 0,
            "containers": [],
            "command": "",
            "error": _trim_probe_output(f"portainer_exception:{exc}", 200),
            "source": "portainer_api",
            "api": "portainer",
            "method": "",
            "attempts": [],
            "auth_used": False,
        }
    if not str(portainer_result.get("error", "")).strip():
        portainer_result["source"] = "portainer_api"
        portainer_result["fallback_error"] = str(webapi_result.get("error", "")).strip()
        return portainer_result

    try:
        cli_result = _collect_docker_containers(dry_run)
    except Exception as exc:
        cli_result = {
            "count": 0,
            "running_count": 0,
            "containers": [],
            "command": "",
            "error": _trim_probe_output(f"docker_cli_exception:{exc}", 200),
        }
    cli_error = str(cli_result.get("error", "")).strip()
    cli_count = int(cli_result.get("count", 0) or 0)
    webapi_error = str(webapi_result.get("error", "")).strip()
    portainer_error = str(portainer_result.get("error", "")).strip()

    if cli_count > 0 or not cli_error:
        cli_result["source"] = "docker_cli"
        cli_result["fallback_error"] = " | ".join(
            [item for item in (webapi_error, portainer_error) if item]
        )
        return cli_result

    combined_errors = " | ".join(
        [part for part in (webapi_error, portainer_error, cli_error) if part]
    )
    return {
        **cli_result,
        "source": "unavailable",
        "error": combined_errors or "docker_data_unavailable",
        "fallback_error": " | ".join([part for part in (webapi_error, portainer_error) if part]),
        "portainer_hint": (
            f"Portainer als Fallback moeglich: {_dsm_ui_links().get('portainer_url', '')}"
            " (API-Key/Token noetig)."
        ),
    }


def _snmp_cfg() -> dict[str, Any]:
    cfg = _dsm_settings()
    snmp = cfg.get("snmp", {})
    return snmp if isinstance(snmp, dict) else {}


def _snmp_timeout() -> int:
    raw = _snmp_cfg().get("timeout_seconds", 5)
    try:
        timeout_s = int(raw)
    except (TypeError, ValueError):
        timeout_s = 5
    return max(2, min(timeout_s, 15))


def _snmp_target_host() -> str:
    snmp = _snmp_cfg()
    explicit = str(snmp.get("host", "")).strip()
    if explicit:
        return explicit
    cfg_host = str(_dsm_settings().get("host", "")).strip()
    if cfg_host and not cfg_host.startswith(("http://", "https://")):
        return cfg_host
    return "192.168.178.200"


def _snmp_enabled() -> bool:
    return bool(_snmp_cfg().get("enabled", False))


def _snmp_community() -> str:
    community = str(_snmp_cfg().get("community", "public")).strip()
    return community or "public"


def _snmp_secret(ref_key: str) -> str:
    cfg = _snmp_cfg()
    ref = str(cfg.get(ref_key, "")).strip()
    if not ref:
        return ""
    return (read_secret_file(ref) or "").strip()


def _snmp_version() -> str:
    version = str(_snmp_cfg().get("version", "2c")).strip().lower()
    return version if version in {"1", "2c", "3"} else "2c"


def _snmp_v3_user() -> str:
    return str(_snmp_cfg().get("user", "")).strip()


def _snmp_v3_auth_protocol() -> str:
    value = str(_snmp_cfg().get("auth_protocol", "SHA")).strip().upper()
    return value if value in {"MD5", "SHA", "SHA224", "SHA256", "SHA384", "SHA512"} else "SHA"


def _snmp_v3_priv_protocol() -> str:
    value = str(_snmp_cfg().get("priv_protocol", "AES")).strip().upper()
    return value if value in {"DES", "AES", "AES128", "AES192", "AES256"} else "AES"


def _run_snmpwalk(oid: str, dry_run: bool = False) -> tuple[str, str, str]:
    target = _snmp_target_host()
    timeout_s = _snmp_timeout()
    version = _snmp_version()

    command = ""
    if version in {"1", "2c"}:
        community = _snmp_community()
        command = (
            f"snmpwalk -v{version} -c {shlex.quote(community)} -On -t {timeout_s} "
            f"{shlex.quote(target)} {shlex.quote(oid)}"
        )
    else:
        user = _snmp_v3_user()
        auth_protocol = _snmp_v3_auth_protocol()
        priv_protocol = _snmp_v3_priv_protocol()
        auth_password = _snmp_secret("auth_password_secret")
        priv_password = _snmp_secret("priv_password_secret")
        priv_enabled = bool(_snmp_cfg().get("priv_enabled", True))

        if not user or not auth_password:
            return "", "", "snmpv3_config_missing:user_or_auth_password"
        if priv_enabled and not priv_password:
            return "", "", "snmpv3_priv_enabled_but_password_missing"

        level = "authPriv" if priv_enabled else "authNoPriv"
        command = (
            f"snmpwalk -v3 -l {level} -u {shlex.quote(user)} -a {auth_protocol} "
            f"-A {shlex.quote(auth_password)} -On -t {timeout_s} "
            f"{shlex.quote(target)} {shlex.quote(oid)}"
        )
        if priv_enabled:
            command = f"{command} -x {priv_protocol} -X {shlex.quote(priv_password)}"

    stdout, stderr = _execute_dsm_cmd(command, dry_run)
    return command, stdout, stderr


def _extract_int(text: str) -> int | None:
    match = re.search(r"-?\d+", text or "")
    if not match:
        return None
    try:
        return int(match.group(0))
    except ValueError:
        return None


def _parse_snmp_lines(raw: str) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for line in (raw or "").splitlines():
        row = line.strip()
        if not row or "=" not in row:
            continue
        oid, rhs = row.split("=", 1)
        rhs_value = rhs.split(":", 1)[-1].strip()
        rows.append((oid.strip(), rhs_value.strip().strip('"')))
    return rows


def _parse_float(text: str) -> float | None:
    match = re.search(r"-?\d+(?:\.\d+)?", text or "")
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _read_snmp_snapshot(dry_run: bool = False) -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "enabled": _snmp_enabled(),
        "reachable": False,
        "host": _snmp_target_host(),
        "fan_rpm": {},
        "fan_status": {},
        "system_temp_c": None,
        "system_info": {},
        "synology_system": {},
        "disk_temps": {},
        "disk_smart": {},
        "disk_details": {},
        "raid": {},
        "interfaces": {},
        "commands": [],
        "errors": [],
    }
    if dry_run or not snapshot["enabled"]:
        return snapshot

    command_specs = (
        ("system_mib", ".1.3.6.1.2.1.1"),
        ("interfaces", ".1.3.6.1.2.1.2"),
        ("synology_system", ".1.3.6.1.4.1.6574.1"),
        ("fan", ".1.3.6.1.4.1.6574.1.4"),
        ("system_temp", ".1.3.6.1.4.1.6574.1.2"),
        ("disk_table", ".1.3.6.1.4.1.6574.2.1.1"),
        ("raid", ".1.3.6.1.4.1.6574.3"),
    )
    disk_status_map = {
        1: "normal",
        2: "initialized",
        3: "notInitialized",
        4: "systemPartitionFailed",
        5: "crashed",
    }
    fan_status_map = {
        1: "normal",
        2: "failed",
        3: "warning",
    }
    oper_status_map = {
        1: "up",
        2: "down",
        3: "testing",
        4: "unknown",
        5: "dormant",
        6: "notPresent",
        7: "lowerLayerDown",
    }
    synology_system_status_map = {1: "normal", 2: "failed"}
    raid_status_map = {
        1: "normal",
        2: "degraded",
        3: "rebuilding",
        4: "migrating",
        5: "expanding",
        6: "crashed",
    }

    for key, oid in command_specs:
        command, stdout, stderr = _run_snmpwalk(oid, dry_run)
        snapshot["commands"].append({"key": key, "command": command})
        if stderr.strip():
            snapshot["errors"].append(_trim_probe_output(stderr))
        if not stdout.strip():
            continue
        snapshot["reachable"] = True
        rows = _parse_snmp_lines(stdout)
        if key == "system_mib":
            for snmp_oid, value in rows:
                if snmp_oid.endswith(".1.0"):
                    snapshot["system_info"]["sysDescr"] = value
                elif snmp_oid.endswith(".2.0"):
                    snapshot["system_info"]["sysObjectID"] = value
                elif snmp_oid.endswith(".3.0"):
                    snapshot["system_info"]["sysUpTime"] = value
                elif snmp_oid.endswith(".4.0"):
                    snapshot["system_info"]["sysContact"] = value
                elif snmp_oid.endswith(".5.0"):
                    snapshot["system_info"]["sysName"] = value
                elif snmp_oid.endswith(".6.0"):
                    snapshot["system_info"]["sysLocation"] = value
        elif key == "interfaces":
            interfaces: dict[str, dict[str, Any]] = snapshot.get("interfaces", {})
            for snmp_oid, value in rows:
                parts = snmp_oid.split(".")
                if len(parts) < 2:
                    continue
                field_id = parts[-2]
                idx = parts[-1]
                row_obj = interfaces.setdefault(idx, {"index": idx})
                if field_id == "2":
                    row_obj["name"] = value
                elif field_id == "6":
                    row_obj["mac"] = value
                elif field_id == "8":
                    state_num = _extract_int(value)
                    row_obj["status"] = oper_status_map.get(state_num or 0, f"status_{state_num}")
                elif field_id == "10":
                    in_octets = _extract_int(value)
                    if in_octets is not None:
                        row_obj["rx_octets"] = in_octets
                elif field_id == "16":
                    out_octets = _extract_int(value)
                    if out_octets is not None:
                        row_obj["tx_octets"] = out_octets
            snapshot["interfaces"] = interfaces
        elif key == "synology_system":
            system_obj: dict[str, Any] = snapshot.get("synology_system", {})
            for snmp_oid, value in rows:
                if snmp_oid.endswith(".1.1.0"):
                    status_num = _extract_int(value)
                    system_obj["system_status"] = synology_system_status_map.get(
                        status_num or 0, f"status_{status_num}"
                    )
                elif snmp_oid.endswith(".1.5.1.0"):
                    system_obj["model_name"] = value
                elif snmp_oid.endswith(".1.5.2.0"):
                    system_obj["serial_number"] = value
                elif snmp_oid.endswith(".1.5.3.0"):
                    system_obj["dsm_version"] = value
                elif snmp_oid.endswith(".1.2.0"):
                    temp_value = _parse_float(value)
                    if temp_value is not None:
                        system_obj["temperature_c"] = temp_value
            snapshot["synology_system"] = system_obj
        elif key == "fan":
            for snmp_oid, value in rows:
                value_int = _extract_int(value)
                if value_int is None:
                    continue
                # Synology MIB fan table:
                # ...6574.1.4.1.<idx> = status
                # ...6574.1.4.2.<idx> = speed RPM (model dependent)
                if ".1.3.6.1.4.1.6574.1.4.1." in snmp_oid:
                    fan_idx = snmp_oid.rsplit(".", 1)[-1]
                    snapshot["fan_status"][f"fan_{fan_idx}"] = fan_status_map.get(
                        value_int, f"status_{value_int}"
                    )
                    continue

                if ".1.3.6.1.4.1.6574.1.4.2." in snmp_oid:
                    # Reject status-like or implausible values in RPM field.
                    if 100 <= value_int <= 10000:
                        fan_idx = snmp_oid.rsplit(".", 1)[-1]
                        snapshot["fan_rpm"][f"fan_{fan_idx}"] = value_int
                    continue

                # Fallback for vendor variants: only accept plausible RPM range.
                if 100 <= value_int <= 10000:
                    fan_idx = snmp_oid.rsplit(".", 1)[-1]
                    snapshot["fan_rpm"][f"fan_{fan_idx}"] = value_int
        elif key == "system_temp":
            for snmp_oid, value in rows:
                value_int = _extract_int(value)
                if value_int is None:
                    continue
                if ".1.3.6.1.4.1.6574.1.2." in snmp_oid:
                    snapshot["system_temp_c"] = float(value_int)
                    break
        elif key == "disk_table":
            details: dict[str, dict[str, Any]] = snapshot.get("disk_details", {})
            for snmp_oid, value in rows:
                parts = snmp_oid.split(".")
                if len(parts) < 2:
                    continue
                entry_id = parts[-2]
                disk_idx = parts[-1]
                row_obj = details.setdefault(disk_idx, {"index": disk_idx})
                # disk temperature commonly at ...2.1.1.6.<idx>
                if entry_id == "6":
                    value_int = _extract_int(value)
                    if value_int is not None and -20 <= value_int <= 120:
                        snapshot["disk_temps"][f"disk_{disk_idx}"] = float(value_int)
                        row_obj["temperature_c"] = float(value_int)
                # disk status commonly at ...2.1.1.5.<idx>
                if entry_id == "5":
                    value_int = _extract_int(value)
                    if value_int is not None:
                        mapped = disk_status_map.get(value_int, f"status_{value_int}")
                        snapshot["disk_smart"][f"disk_{disk_idx}"] = mapped
                        row_obj["smart_status"] = mapped
                if entry_id == "2":
                    row_obj["disk_id"] = value
                if entry_id == "3":
                    row_obj["model"] = value
                if entry_id in {"4", "7", "8", "9", "10", "11", "12"} and value:
                    row_obj[f"field_{entry_id}"] = value
            snapshot["disk_details"] = details
        elif key == "raid":
            raid_obj: dict[str, dict[str, Any]] = snapshot.get("raid", {})
            for snmp_oid, value in rows:
                parts = snmp_oid.split(".")
                if len(parts) < 2:
                    continue
                field_id = parts[-2]
                raid_idx = parts[-1]
                row_obj = raid_obj.setdefault(raid_idx, {"index": raid_idx})
                if field_id == "2":
                    row_obj["raid_type"] = value
                elif field_id == "3":
                    status_num = _extract_int(value)
                    row_obj["status"] = raid_status_map.get(status_num or 0, f"status_{status_num}")
                elif field_id == "4":
                    used_bytes = _extract_int(value)
                    row_obj["used_bytes"] = used_bytes if used_bytes is not None else value
                elif field_id == "5":
                    total_bytes = _extract_int(value)
                    row_obj["total_bytes"] = total_bytes if total_bytes is not None else value
                elif field_id in {"6", "7"}:
                    progress = _extract_int(value)
                    row_obj["rebuild_progress"] = progress if progress is not None else value
            snapshot["raid"] = raid_obj

    return snapshot


def _parse_port_number(endpoint: str) -> int | None:
    value = endpoint.strip().strip("[]")
    if ":" not in value:
        return None
    tail = value.rsplit(":", 1)[-1]
    if not tail.isdigit():
        return None
    port = int(tail)
    if port < 1 or port > 65535:
        return None
    return port


def _extract_process_from_ss(row: str) -> tuple[int | None, str | None]:
    # Example: users:(("nginx",pid=31,fd=6))
    pid_match = re.search(r"pid=(\d+)", row)
    prog_match = re.search(r'"([^"]+)"', row)
    pid = int(pid_match.group(1)) if pid_match else None
    prog = prog_match.group(1) if prog_match else None
    return pid, prog


def _extract_process_from_netstat(program_field: str) -> tuple[int | None, str | None]:
    # Example: 1234/nginx
    value = (program_field or "").strip()
    if not value or value == "-":
        return None, None
    if "/" in value:
        pid_raw, prog = value.split("/", 1)
        pid = int(pid_raw) if pid_raw.isdigit() else None
        return pid, prog or None
    return (int(value), None) if value.isdigit() else (None, value)


def _parse_socket_rows(output: str, source: str) -> list[dict[str, Any]]:
    sockets: list[dict[str, Any]] = []
    for line in output.splitlines():
        row = line.strip()
        if not row or row.lower().startswith(("netid", "active", "proto")):
            continue
        parts = re.split(r"\s+", row)
        if not parts:
            continue
        proto = parts[0].lower()
        if not proto.startswith(("tcp", "udp")):
            continue

        state = "LISTEN" if proto.startswith("tcp") else "UNCONN"
        local = ""
        pid: int | None = None
        program: str | None = None

        if source == "ss":
            # ss -tulpen: Netid State Recv-Q Send-Q Local:Port Peer:Port Process
            if len(parts) >= 5:
                state = parts[1]
                local = parts[4]
            pid, program = _extract_process_from_ss(row)
        else:
            # netstat -tulpen: Proto Recv-Q Send-Q Local:Port Foreign:Port State User Inode PID/Program
            if len(parts) >= 9:
                local = parts[3]
                if proto.startswith("tcp"):
                    state = parts[5]
                    pid, program = _extract_process_from_netstat(parts[8])
                else:
                    state = "UNCONN"
                    pid, program = _extract_process_from_netstat(parts[7])

        port = _parse_port_number(local)
        if port is None:
            continue
        if state.upper() not in {"LISTEN", "UNCONN"}:
            continue

        sockets.append(
            {
                "protocol": proto,
                "state": state.upper(),
                "local": local,
                "port": port,
                "pid": pid,
                "program": program,
            }
        )
    return sockets


def _collect_open_ports(dry_run: bool = False) -> dict[str, Any]:
    ss_output = ""
    netstat_output = ""
    used_cmd = ""
    stderr = ""

    for cmd in ("ss -tulpen", "sudo ss -tulpen"):
        stdout, err = _execute_dsm_cmd(cmd, dry_run)
        if stdout.strip():
            ss_output = stdout
            used_cmd = cmd
            stderr = err
            break
        if err.strip():
            stderr = err
            used_cmd = cmd

    for cmd in ("netstat -tulpen", "sudo netstat -tulpen"):
        stdout, err = _execute_dsm_cmd(cmd, dry_run)
        if stdout.strip():
            netstat_output = stdout
            if not used_cmd:
                used_cmd = cmd
            if err.strip():
                stderr = f"{stderr} | {err}".strip(" |")
            break
        if err.strip() and not stderr:
            stderr = err

    sockets = _parse_socket_rows(ss_output, "ss")
    if not sockets:
        sockets = _parse_socket_rows(netstat_output, "netstat")

    entries: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()
    for item in sockets:
        key = (str(item["protocol"]), str(item["local"]), int(item["port"]))
        if key in seen:
            continue
        seen.add(key)
        entries.append({"protocol": item["protocol"], "local": item["local"], "port": item["port"]})
    entries.sort(key=lambda item: (int(item["port"]), str(item["protocol"])))

    detailed = sorted(sockets, key=lambda item: (int(item["port"]), str(item["protocol"])))
    unique_ports = sorted({int(item["port"]) for item in detailed})
    tcp_listen_count = len([item for item in detailed if str(item["protocol"]).startswith("tcp")])
    udp_listen_count = len([item for item in detailed if str(item["protocol"]).startswith("udp")])

    docker_grep_cmd = "ss -tulpen | grep docker"
    docker_lines, docker_err = _execute_dsm_cmd(docker_grep_cmd, dry_run)
    if not docker_lines.strip():
        docker_grep_cmd = "sudo ss -tulpen | grep docker"
        docker_lines, docker_err = _execute_dsm_cmd(docker_grep_cmd, dry_run)

    containerd_grep_cmd = "ss -tulpen | grep containerd"
    containerd_lines, containerd_err = _execute_dsm_cmd(containerd_grep_cmd, dry_run)
    if not containerd_lines.strip():
        containerd_grep_cmd = "sudo ss -tulpen | grep containerd"
        containerd_lines, containerd_err = _execute_dsm_cmd(containerd_grep_cmd, dry_run)

    return {
        "count": len(entries),
        "ports": entries,
        "listen_sockets": detailed,
        "used_port_count": len(unique_ports),
        "used_ports": unique_ports,
        "tcp_listen_count": tcp_listen_count,
        "udp_listen_count": udp_listen_count,
        "docker_ss_grep": {
            "command": docker_grep_cmd,
            "lines": [line for line in docker_lines.splitlines() if line.strip()],
            "error": _trim_probe_output(docker_err),
        },
        "containerd_ss_grep": {
            "command": containerd_grep_cmd,
            "lines": [line for line in containerd_lines.splitlines() if line.strip()],
            "error": _trim_probe_output(containerd_err),
        },
        "netstat": {
            "command": "netstat -tulpen",
            "raw": _trim_probe_output(netstat_output, 4000),
        },
        "command": used_cmd,
        "error": _trim_probe_output(stderr),
    }


def _collect_docker_containers(dry_run: bool = False) -> dict[str, Any]:
    commands = (
        "docker ps",
        "docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'",
    )
    output = ""
    used_cmd = ""
    stderr = ""
    non_allowlist_error = ""
    for cmd in commands:
        stdout, err = _execute_dsm_cmd(cmd, dry_run)
        if stdout.strip():
            output = stdout
            used_cmd = cmd
            stderr = err
            break
        if err.strip():
            if "allowlisted" not in err.lower() and not non_allowlist_error:
                non_allowlist_error = err
            stderr = err
            used_cmd = cmd
    if non_allowlist_error and not output.strip():
        stderr = non_allowlist_error

    containers: list[dict[str, Any]] = []
    for line in output.splitlines():
        row = line.strip()
        if not row:
            continue
        if row.lower().startswith("container id"):
            continue

        cols = row.split("\t")
        if len(cols) >= 4:
            name, image, status, ports = cols[0], cols[1], cols[2], cols[3]
        else:
            # Fallback parser for plain `docker ps` table output.
            # Typical columns: CONTAINER ID | IMAGE | COMMAND | CREATED | STATUS | PORTS | NAMES
            parts = [part.strip() for part in re.split(r"\s{2,}", row) if part.strip()]
            if len(parts) < 3:
                continue
            name = parts[-1]
            image = parts[1] if len(parts) > 1 else ""
            status = ""
            ports = ""
            for part in parts:
                lower = part.lower()
                if (not status) and (lower.startswith("up") or lower.startswith("exited")):
                    status = part
                if (not ports) and ("->" in part or ":" in part):
                    ports = part

        containers.append(
            {
                "name": name.strip(),
                "image": image.strip(),
                "status": status.strip(),
                "ports": ports.strip(),
                "running": "up" in status.lower(),
            }
        )
    if not used_cmd:
        used_cmd = commands[0]
    if not output.strip() and not stderr.strip():
        stderr = "docker_command_unavailable_or_not_allowed"

    return {
        "count": len(containers),
        "running_count": len([c for c in containers if c.get("running")]),
        "containers": containers,
        "command": used_cmd,
        "error": _trim_probe_output(stderr),
    }


def _detect_dsm_backup_task(
    dry_run: bool = False,
    backup_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    manual_command = (
        "cd /volume1/docker/bohub && "
        "DATA_ROOT=/volume1/docker/bohub-data "
        "RETENTION_DAYS=14 bash ./scripts/backup_db.sh"
    )
    if dry_run:
        return {
            "manual_setup_required": True,
            "manual_setup_hint": "Auf DSM manuell im Aufgabenplaner anlegen.",
            "manual_setup_path": "Systemsteuerung -> Aufgabenplaner -> Erstellen -> Geplante Aufgabe -> Benutzerdefiniertes Skript",
            "manual_setup_command": manual_command,
            "task_detected": False,
            "task_source": None,
            "task_matches": [],
        }

    command_candidates: list[tuple[str, str]] = [
        (
            "crontab",
            "crontab -l 2>/dev/null | grep -E 'backup_db\\.sh|bohub-data/logs/db-backup-cron\\.log' | head -n 5",
        ),
        (
            "sudo_crontab",
            "sudo crontab -l 2>/dev/null | grep -E 'backup_db\\.sh|bohub-data/logs/db-backup-cron\\.log' | head -n 5",
        ),
        (
            "synoschedtask",
            "/usr/syno/bin/synoschedtask --get 2>/dev/null | grep -E 'backup_db\\.sh|db-backup-cron\\.log|last_backup_status\\.json|bohub-data/backups/db' | head -n 10",
        ),
        (
            "synoschedtask_fallback",
            "synoschedtask --get 2>/dev/null | grep -E 'backup_db\\.sh|db-backup-cron\\.log|last_backup_status\\.json|bohub-data/backups/db' | head -n 10",
        ),
        (
            "etc_crontab",
            "cat /etc/crontab 2>/dev/null | grep -E 'backup_db\\.sh|db-backup-cron\\.log|last_backup_status\\.json|bohub-data/backups/db' | head -n 5",
        ),
    ]

    for source, command in command_candidates:
        stdout, _ = _execute_dsm_cmd(command, dry_run)
        lines = [line.strip() for line in stdout.splitlines() if line.strip()]
        if lines:
            return {
                "manual_setup_required": True,
                "manual_setup_hint": "Auf DSM manuell im Aufgabenplaner anlegen.",
                "manual_setup_path": "Systemsteuerung -> Aufgabenplaner -> Erstellen -> Geplante Aufgabe -> Benutzerdefiniertes Skript",
                "manual_setup_command": manual_command,
                "task_detected": True,
                "task_source": source,
                "task_matches": lines[:5],
            }

    status_file = str((backup_meta or {}).get("status_file") or "").strip()
    if status_file:
        status_label = str((backup_meta or {}).get("last_run_status") or "unknown")
        finished_at = str((backup_meta or {}).get("last_run_finished_utc") or "--")
        return {
            "manual_setup_required": True,
            "manual_setup_hint": "Auf DSM manuell im Aufgabenplaner anlegen.",
            "manual_setup_path": "Systemsteuerung -> Aufgabenplaner -> Erstellen -> Geplante Aufgabe -> Benutzerdefiniertes Skript",
            "manual_setup_command": manual_command,
            "task_detected": True,
            "task_source": "status_json",
            "task_matches": [f"{status_file} | status={status_label} | finished={finished_at}"],
        }

    return {
        "manual_setup_required": True,
        "manual_setup_hint": "Auf DSM manuell im Aufgabenplaner anlegen.",
        "manual_setup_path": "Systemsteuerung -> Aufgabenplaner -> Erstellen -> Geplante Aufgabe -> Benutzerdefiniertes Skript",
        "manual_setup_command": manual_command,
        "task_detected": False,
        "task_source": None,
        "task_matches": [],
    }


def _read_db_backup_status() -> dict[str, Any]:
    def _to_int(value: Any) -> int | None:
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            try:
                return int(float(text))
            except ValueError:
                return None
        return None

    for path in _DB_BACKUP_STATUS_CANDIDATES:
        if not path.exists():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue

        status_value = str(payload.get("status") or "").strip().lower()
        ok_value = payload.get("ok")
        if isinstance(ok_value, bool):
            ok = ok_value
        elif status_value:
            ok = status_value == "success"
        else:
            ok = False

        started_utc = payload.get("last_run_started_utc")
        finished_utc = payload.get("last_run_finished_utc")
        error_value = payload.get("error")
        error_text = str(error_value).strip() if error_value is not None else ""

        return {
            "status_file_found": True,
            "status_file": str(path),
            "last_run_status": status_value or None,
            "last_run_ok": ok,
            "last_run_error": error_text or None,
            "last_run_started_utc": str(started_utc).strip() if started_utc else None,
            "last_run_finished_utc": str(finished_utc).strip() if finished_utc else None,
            "last_run_duration_s": _to_int(payload.get("duration_seconds")),
            "last_run_backup_file": str(payload.get("backup_file") or "").strip() or None,
            "last_run_backup_size_bytes": _to_int(payload.get("backup_size_bytes")),
            "last_run_backup_count": _to_int(payload.get("backup_file_count")),
            "last_run_retention_days": _to_int(payload.get("retention_days")),
        }

    return {
        "status_file_found": False,
        "status_file": None,
        "last_run_status": None,
        "last_run_ok": None,
        "last_run_error": None,
        "last_run_started_utc": None,
        "last_run_finished_utc": None,
        "last_run_duration_s": None,
        "last_run_backup_file": None,
        "last_run_backup_size_bytes": None,
        "last_run_backup_count": None,
        "last_run_retention_days": None,
    }


def _read_db_backup_runs(limit: int = 10) -> dict[str, Any]:
    entries: list[str] = []
    source = "none"
    status_meta = _read_db_backup_status()
    if status_meta.get("status_file_found"):
        finished = status_meta.get("last_run_finished_utc") or "--"
        status = status_meta.get("last_run_status") or ("success" if status_meta.get("last_run_ok") else "unknown")
        file_name = status_meta.get("last_run_backup_file") or "--"
        size_bytes = status_meta.get("last_run_backup_size_bytes")
        size_text = f"{size_bytes} bytes" if isinstance(size_bytes, int) else "--"
        duration = status_meta.get("last_run_duration_s")
        duration_text = f"{duration}s" if isinstance(duration, int) else "--"
        status_line = (
            f"{finished} | status={status} | file={Path(file_name).name if file_name != '--' else file_name} "
            f"| size={size_text} | duration={duration_text}"
        )
        entries.append(status_line)
        error_text = status_meta.get("last_run_error")
        if error_text:
            entries.append(f"error: {error_text}")
        source = f"status_json:{status_meta.get('status_file')}"

    for path in _DB_BACKUP_LOG_CANDIDATES:
        if not path.exists():
            continue
        try:
            lines = [
                line.strip()
                for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()
                if line.strip()
            ]
        except Exception:
            continue
        if lines:
            remaining = max(limit - len(entries), 0)
            if remaining > 0:
                entries.extend(lines[-remaining:])
            source = f"{source}+{path}" if source != "none" else str(path)
            break

    backup_files: list[Path] = []
    for directory in _DB_BACKUP_DIR_CANDIDATES:
        if not directory.exists():
            continue
        try:
            for candidate in directory.glob("bohub-*.db.gz"):
                if candidate.is_file():
                    backup_files.append(candidate)
            for candidate in directory.glob("bohub-*.db"):
                if candidate.is_file():
                    backup_files.append(candidate)
        except Exception:
            continue

    backup_files.sort(key=lambda file_path: file_path.stat().st_mtime, reverse=True)
    latest_file = backup_files[0] if backup_files else None

    if not entries and backup_files:
        source = "backup_files"
        for file_path in backup_files[:limit]:
            try:
                mtime = datetime.fromtimestamp(file_path.stat().st_mtime).isoformat()
                size = file_path.stat().st_size
            except OSError:
                mtime = "--"
                size = 0
            entries.append(f"{mtime} | {file_path.name} | {size} bytes")

    return {
        "last_runs": entries[:limit],
        "last_runs_source": source,
        "backup_file_count": len(backup_files),
        "latest_backup_file": latest_file.name if latest_file else None,
        "latest_backup_mtime": (
            datetime.fromtimestamp(latest_file.stat().st_mtime).isoformat() if latest_file else None
        ),
        **status_meta,
    }


def _fetch_dsm_api_catalog(dry_run: bool = False) -> dict[str, Any]:
    webapi_cfg = _webapi_cfg()
    enabled = bool(webapi_cfg.get("enabled", True))
    now = time.time()
    if not dry_run and (_WEBAPI_CACHE.get("payload") is not None):
        age = now - float(_WEBAPI_CACHE.get("ts", 0.0))
        if age < _WEBAPI_CACHE_TTL_S:
            cached = dict(_WEBAPI_CACHE["payload"])
            cached["cached"] = True
            cached["cache_age_s"] = int(age)
            return cached

    base = _webapi_base_url()
    base_candidates = _webapi_base_candidates()
    timeout_s = _webapi_timeout()
    verify_ssl = _webapi_verify_ssl()
    query_params = {
        "api": "SYNO.API.Info",
        "version": 1,
        "method": "query",
        "query": "all",
    }

    result: dict[str, Any] = {
        "reachable": False,
        "base": base,
        "api_count": 0,
        "hardware_apis": [],
        "catalog": [],
        "auth_used": False,
        "enabled": enabled,
        "cached": False,
        "cache_age_s": 0,
        "error": None,
        "attempts": [],
    }

    if dry_run or not enabled:
        return result

    def _describe_api_de(api_name: str) -> tuple[str, str, str]:
        for prefix, group_name, purpose in _API_GROUP_HINTS:
            if api_name.startswith(prefix):
                return group_name, f"{group_name}: {api_name}", purpose
        fallback_group = "Sonstige DSM-API"
        return (
            fallback_group,
            f"{fallback_group}: {api_name}",
            "Spezifische API fuer Modul- oder Paketfunktionen",
        )

    def _build_catalog(data: Any) -> list[dict[str, Any]]:
        if not isinstance(data, dict):
            return []
        rows: list[dict[str, Any]] = []
        for api_name, meta in data.items():
            meta_dict = meta if isinstance(meta, dict) else {}
            group_de, display_name_de, purpose_de = _describe_api_de(str(api_name))
            rows.append(
                {
                    "api": str(api_name),
                    "display_name_de": display_name_de,
                    "group_de": group_de,
                    "purpose_de": purpose_de,
                    "path": str(meta_dict.get("path", "")),
                    "minVersion": meta_dict.get("minVersion"),
                    "maxVersion": meta_dict.get("maxVersion"),
                    "requestFormat": meta_dict.get("requestFormat"),
                }
            )
        rows.sort(key=lambda item: item["api"])
        return rows

    def _apply_payload(payload: Any, auth_used: bool = False) -> bool:
        if not isinstance(payload, dict):
            return False
        if not payload.get("success"):
            error_obj = payload.get("error")
            result["error"] = str(error_obj) if error_obj else "webapi_query_failed"
            return False
        data = payload.get("data", {})
        catalog = _build_catalog(data)
        hardware_like = [
            row["api"]
            for row in catalog
            if (
                "Hardware" in row["api"]
                or ".Thermal" in row["api"]
                or ".Storage" in row["api"]
                or ".System" in row["api"]
                or ".Fan" in row["api"]
            )
        ]
        result.update(
            {
                "reachable": True,
                "api_count": len(catalog),
                "hardware_apis": hardware_like[:50],
                "catalog": catalog,
                "auth_used": auth_used,
                "error": None,
            }
        )
        return True

    try:
        with httpx.Client(timeout=timeout_s, verify=verify_ssl) as client:
            for candidate in base_candidates:
                result["base"] = candidate
                query_url = f"{candidate}/webapi/query.cgi"
                try:
                    # User requested direct API.Info endpoint as source of truth.
                    response = client.get(
                        f"{candidate}/webapi/entry.cgi",
                        params={"api": "SYNO.API.Info", "version": 1, "method": "query"},
                    )
                    payload = response.json() if response.text else {}
                    success = _apply_payload(payload, auth_used=False)
                    if not success:
                        response = client.get(query_url, params=query_params)
                        payload = response.json() if response.text else {}
                        success = _apply_payload(payload, auth_used=False)

                    result["attempts"].append(
                        {
                            "base": candidate,
                            "ok": bool(success),
                            "status_code": response.status_code,
                        }
                    )
                    if success:
                        _WEBAPI_CACHE["ts"] = now
                        _WEBAPI_CACHE["payload"] = dict(result)
                        return result
                except Exception as exc:
                    result["attempts"].append(
                        {
                            "base": candidate,
                            "ok": False,
                            "error": str(exc),
                        }
                    )
                    continue
    except Exception as exc:
        result["error"] = str(exc)

    if result.get("attempts"):
        last_attempt = result["attempts"][-1]
        if isinstance(last_attempt, dict):
            result["error"] = str(last_attempt.get("error", "timed out"))

    _WEBAPI_CACHE["ts"] = now
    _WEBAPI_CACHE["payload"] = dict(result)
    return result


def _is_required_api(api_name: str) -> bool:
    return any(api_name.startswith(prefix) for prefix in _REQUIRED_WEBAPI_PREFIXES)


def _split_required_catalog(catalog: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    required = [entry for entry in catalog if _is_required_api(str(entry.get("api", "")))]
    return required, max(0, len(catalog) - len(required))


def get_webapi_catalog_view(
    required_only: bool = True,
    query: str | None = None,
    page: int = 1,
    page_size: int = 200,
    dry_run: bool = False,
) -> dict[str, Any]:
    info = _fetch_dsm_api_catalog(dry_run)
    full_catalog = list(info.get("catalog", [])) if isinstance(info.get("catalog"), list) else []
    required_catalog, other_count = _split_required_catalog(full_catalog)

    source_catalog = required_catalog if required_only else full_catalog
    q = (query or "").strip().lower()
    if q:
        source_catalog = [
            row
            for row in source_catalog
            if q in str(row.get("api", "")).lower() or q in str(row.get("path", "")).lower()
        ]

    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 500))
    start = (page - 1) * page_size
    end = start + page_size
    items = source_catalog[start:end]

    return {
        "reachable": bool(info.get("reachable")),
        "base": info.get("base"),
        "error": info.get("error"),
        "required_only": required_only,
        "required_total": len(required_catalog),
        "other_total": other_count,
        "total": len(source_catalog),
        "page": page,
        "page_size": page_size,
        "items": items,
    }


def get_webapi_catalog_summary(dry_run: bool = False) -> dict[str, Any]:
    info = _fetch_dsm_api_catalog(dry_run)
    full_catalog = list(info.get("catalog", [])) if isinstance(info.get("catalog"), list) else []
    required_catalog, other_count = _split_required_catalog(full_catalog)

    group_map: dict[str, dict[str, Any]] = {}
    for row in full_catalog:
        group = str(row.get("group_de", "Sonstige DSM-API")).strip() or "Sonstige DSM-API"
        api = str(row.get("api", "")).strip()
        if group not in group_map:
            group_map[group] = {
                "group": group,
                "total": 0,
                "required": 0,
                "optional": 0,
                "sample_apis": [],
            }
        entry = group_map[group]
        entry["total"] += 1
        if _is_required_api(api):
            entry["required"] += 1
        else:
            entry["optional"] += 1
        if api and len(entry["sample_apis"]) < 5:
            entry["sample_apis"].append(api)

    groups = sorted(group_map.values(), key=lambda item: (-int(item["total"]), str(item["group"])))
    return {
        "reachable": bool(info.get("reachable")),
        "base": info.get("base"),
        "error": info.get("error"),
        "api_count": len(full_catalog),
        "required_api_count": len(required_catalog),
        "other_api_count": other_count,
        "group_count": len(groups),
        "groups": groups,
    }


def get_docker_overview(dry_run: bool = False) -> dict[str, Any]:
    webapi_info = _fetch_dsm_api_catalog(dry_run)
    full_catalog = (
        list(webapi_info.get("catalog", [])) if isinstance(webapi_info.get("catalog"), list) else []
    )
    required_catalog, other_count = _split_required_catalog(full_catalog)
    docker_info = _collect_docker_containers_resolved(dry_run, webapi_info)
    return {
        "timestamp": datetime.utcnow().isoformat(),
        "links": _dsm_ui_links(),
        "docker": docker_info,
        "network": _collect_open_ports(dry_run),
        "webapi": {
            **{k: v for k, v in webapi_info.items() if k != "catalog"},
            "required_api_count": len(required_catalog),
            "other_api_count": other_count,
        },
    }


def get_ports_overview(
    dry_run: bool = False,
    protocol: str | None = None,
    program: str | None = None,
    state: str | None = None,
    limit: int = 200,
) -> dict[str, Any]:
    base = _collect_open_ports(dry_run)
    sockets = list(base.get("listen_sockets", []) or [])

    protocol_filter = (protocol or "").strip().lower()
    program_filter = (program or "").strip().lower()
    state_filter = (state or "").strip().upper()
    limit_value = max(1, min(int(limit or 200), 1000))

    if protocol_filter in {"tcp", "udp"}:
        sockets = [
            item for item in sockets if str(item.get("protocol", "")).startswith(protocol_filter)
        ]
    if state_filter:
        sockets = [item for item in sockets if str(item.get("state", "")).upper() == state_filter]
    if program_filter:
        sockets = [
            item for item in sockets if program_filter in str(item.get("program", "")).lower()
        ]

    sockets = sockets[:limit_value]
    unique_ports = sorted(
        {int(item.get("port")) for item in sockets if str(item.get("port", "")).isdigit()}
    )

    return {
        "timestamp": datetime.utcnow().isoformat(),
        "filters": {
            "protocol": protocol_filter or None,
            "program": program_filter or None,
            "state": state_filter or None,
            "limit": limit_value,
        },
        "source": {
            "command": base.get("command", ""),
            "error": base.get("error", ""),
        },
        "summary": {
            "socket_count": len(sockets),
            "used_port_count": len(unique_ports),
            "used_ports": unique_ports,
            "tcp_count": len(
                [item for item in sockets if str(item.get("protocol", "")).startswith("tcp")]
            ),
            "udp_count": len(
                [item for item in sockets if str(item.get("protocol", "")).startswith("udp")]
            ),
        },
        "sockets": sockets,
        "docker_ss_grep": base.get("docker_ss_grep", {}),
        "containerd_ss_grep": base.get("containerd_ss_grep", {}),
        "netstat": base.get("netstat", {}),
    }


def _probe_command(command: str, dry_run: bool = False) -> dict[str, Any]:
    stdout, stderr = _execute_dsm_cmd(command, dry_run)
    return {
        "command": command,
        "stdout": _trim_probe_output(stdout),
        "stderr": _trim_probe_output(stderr),
        "ok": bool((stdout or "").strip()) and not bool((stderr or "").strip()),
    }


def _probe_snmp_oid(oid: str, dry_run: bool = False) -> dict[str, Any]:
    command, stdout, stderr = _run_snmpwalk(oid, dry_run)
    safe_command = command
    if " -A " in safe_command:
        safe_command = re.sub(r" -A \S+", " -A ******", safe_command)
    if " -X " in safe_command:
        safe_command = re.sub(r" -X \S+", " -X ******", safe_command)
    return {
        "command": safe_command or f"snmpwalk {oid}",
        "stdout": _trim_probe_output(stdout),
        "stderr": _trim_probe_output(stderr),
        "ok": bool((stdout or "").strip()) and not bool((stderr or "").strip()),
    }


def _temperatures_from_hwmon(
    hwmon_snapshot: dict[str, dict[str, float]],
    now: datetime,
) -> list[DsmTemperature]:
    results: list[DsmTemperature] = []
    for file_key, metrics in hwmon_snapshot.items():
        for metric_key, metric_value in metrics.items():
            joined = f"{file_key}.{metric_key}".lower()
            if "temp" not in joined:
                continue

            temp_c = _normalize_temperature_value(metric_value)
            if temp_c is None:
                continue

            sensor_type = "cpu" if ("cpu" in joined or "core" in joined) else "system"
            sensor_id = re.sub(r"[^a-z0-9_]+", "_", f"hwmon_{file_key}_{metric_key}".lower())
            sensor_name = f"{file_key}: {metric_key}"
            results.append(
                DsmTemperature(
                    sensor_id=sensor_id,
                    sensor_name=sensor_name,
                    temperature_c=temp_c,
                    status=_evaluate_temp_status(temp_c, sensor_type),
                    timestamp=now,
                )
            )
    return results


def _fans_from_hwmon(
    hwmon_snapshot: dict[str, dict[str, float]],
    now: datetime,
) -> list[DsmFanReading]:
    results: list[DsmFanReading] = []
    seen: set[str] = set()
    for file_key, metrics in hwmon_snapshot.items():
        for metric_key, metric_value in metrics.items():
            joined = f"{file_key}.{metric_key}".lower()
            is_fan_metric = (
                ("fan" in joined and "rpm" in joined)
                or ("fan" in joined and "speed" in joined)
                or ("fan_speed" in joined)
                or ("sys_fan" in joined and "speed" in joined)
                or ("cooling" in joined and "fan" in joined)
            )
            if not is_fan_metric:
                continue
            rpm = int(round(metric_value))
            if rpm < 0:
                continue
            fan_id = re.sub(r"[^a-z0-9_]+", "_", f"hwmon_{file_key}_{metric_key}".lower())
            if fan_id in seen:
                continue
            seen.add(fan_id)
            results.append(
                DsmFanReading(
                    fan_id=fan_id,
                    fan_name=f"{file_key}: {metric_key}",
                    rpm=rpm,
                    timestamp=now,
                )
            )
    return results


def _read_sysfs_fan_inputs(dry_run: bool = False) -> dict[str, int]:
    result: dict[str, int] = {}
    # Method A (preferred on DSM): read fan*_input directly from sysfs with path labels.
    labeled_commands = (
        'for f in /sys/class/hwmon/hwmon*/fan*_input; do [ -f "$f" ] && echo "$f:$(cat "$f" 2>/dev/null)"; done',
        'sudo sh -lc \'for f in /sys/class/hwmon/hwmon*/fan*_input; do [ -f "$f" ] && echo "$f:$(cat "$f" 2>/dev/null)"; done\'',
    )
    labeled_out = ""
    for command in labeled_commands:
        labeled_out, _ = _execute_dsm_cmd(command, dry_run)
        if labeled_out.strip():
            break

    if labeled_out.strip():
        for raw_line in labeled_out.splitlines():
            line = raw_line.strip()
            if not line or ":" not in line:
                continue
            path, value = line.split(":", 1)
            try:
                rpm = int(float(value.strip()))
            except ValueError:
                continue
            if rpm < 0:
                continue
            result[path.strip()] = rpm
        return result

    # Fallback: explicit file discovery + read
    list_out = ""
    for candidate in (
        "find /sys -type f -name 'fan*input' 2>/dev/null",
        "sudo find /sys -type f -name 'fan*input' 2>/dev/null",
    ):
        list_out, _ = _execute_dsm_cmd(candidate, dry_run)
        if list_out.strip():
            break
    paths = [line.strip() for line in list_out.splitlines() if line.strip()][:30]
    for path in paths:
        value_out = ""
        for cat_cmd in (f"cat {path}", f"sudo cat {path}"):
            value_out, _ = _execute_dsm_cmd(cat_cmd, dry_run)
            if value_out.strip():
                break
        value = value_out.strip().splitlines()[0] if value_out.strip() else ""
        if not value:
            continue
        try:
            rpm = int(float(value))
        except ValueError:
            continue
        if rpm < 0:
            continue
        result[path] = rpm
    return result


def _read_synosystemctl_fans(dry_run: bool = False) -> dict[str, int]:
    # Method B: Synology internal fan command (build-dependent form).
    for command in (
        "/usr/syno/bin/synosystemctl --fan",
        "/usr/syno/bin/synosystemctl fan-get",
        "sudo /usr/syno/bin/synosystemctl --fan",
        "sudo /usr/syno/bin/synosystemctl fan-get",
    ):
        stdout, _ = _execute_dsm_cmd(command, dry_run)
        if not stdout.strip():
            continue
        fans: dict[str, int] = {}
        fan_idx = 1
        for raw_line in stdout.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            # Accept forms like "fan1: 1200", "Fan 1 RPM: 1200", etc.
            match = re.search(r"(?i)(fan\s*\d+|fan\d+)?[^0-9]*([0-9]{2,6})\s*(rpm)?", line)
            if not match:
                continue
            rpm = int(match.group(2))
            if rpm <= 0:
                continue
            name = match.group(1) or f"fan{fan_idx}"
            fan_idx += 1
            fans[name.replace(" ", "").lower()] = rpm
        if fans:
            return fans
    return {}


def _read_sensors_fans(dry_run: bool = False) -> dict[str, int]:
    # Method C: sensors output if lm-sensors exists.
    for command in ("sensors", "sudo sensors"):
        stdout, _ = _execute_dsm_cmd(command, dry_run)
        if not stdout.strip():
            continue
        fans: dict[str, int] = {}
        for raw_line in stdout.splitlines():
            line = raw_line.strip()
            match = re.search(r"(?i)(fan\d+)\s*:\s*([0-9]{2,6})\s*RPM", line)
            if not match:
                continue
            fans[match.group(1).lower()] = int(match.group(2))
        if fans:
            return fans
    return {}


def _parse_webapi_fan_data(data: Any) -> tuple[dict[str, int], str]:
    """Parse SYNO.Core.Hardware.FanSpeed response into (fans, fan_mode).

    Known DSM 7.3 response format:
      {"all_disk_temp_fail": "no", "cool_fan": "yes", "dual_fan_speed": "coolfan",
       "fan_support_adjust_by_ext_nic": "no", "fan_type": 11}

    - dual_fan_speed: current fan mode string (e.g. "coolfan", "quietfan", "fullfan")
    - fan_type: hardware type identifier (NOT an RPM value)
    - cool_fan: "yes"/"no" whether cool mode is active
    """
    fans: dict[str, int] = {}
    fan_mode = ""
    if not isinstance(data, dict):
        return fans, fan_mode

    # Extract fan mode from dual_fan_speed or cool_fan
    dual = str(data.get("dual_fan_speed", "")).strip().lower()
    if dual:
        fan_mode = dual
    elif str(data.get("cool_fan", "")).strip().lower() == "yes":
        fan_mode = "cool"

    # Keys that are metadata, not RPM values
    _NON_RPM_KEYS = {
        "fan_type", "fan_mode", "mode", "success", "cool_fan",
        "dual_fan_speed", "all_disk_temp_fail",
        "fan_support_adjust_by_ext_nic",
    }

    # Try list-style responses: fan_speed / fans / items
    for list_key in ("fan_speed", "fans", "items"):
        fan_list = data.get(list_key)
        if isinstance(fan_list, list):
            for idx, fan_entry in enumerate(fan_list):
                if not isinstance(fan_entry, dict):
                    continue
                fid = str(fan_entry.get("fan_id", fan_entry.get("id", f"fan_{idx}")))
                rpm_raw = fan_entry.get(
                    "speed", fan_entry.get("rpm", fan_entry.get("current_speed"))
                )
                try:
                    fans[fid] = int(rpm_raw)
                except (TypeError, ValueError):
                    pass
            if fans:
                return fans, fan_mode

    # Try flat dict style, but only values that look like real RPM (>= 100)
    for key, val in data.items():
        if key in _NON_RPM_KEYS:
            continue
        try:
            rpm = int(val)
            if 100 <= rpm < 20000:
                fans[key] = rpm
        except (TypeError, ValueError):
            pass

    return fans, fan_mode


def _read_fans_webapi(dry_run: bool = False) -> dict[str, Any]:
    """Read fan speed data via SYNO.Core.Hardware.FanSpeed WebAPI."""
    result: dict[str, Any] = {
        "fans": {},
        "fan_mode": "",
        "error": "",
        "source": "webapi",
        "auth_used": False,
        "raw": None,
    }
    if dry_run:
        result["error"] = "dry_run"
        return result

    info = _fetch_dsm_api_catalog(False)
    if not bool(info.get("reachable")):
        result["error"] = "webapi_unreachable"
        return result

    base = str(info.get("base", "")).strip()
    if not base:
        result["error"] = "webapi_base_missing"
        return result

    timeout_s = _webapi_timeout()
    verify_ssl = _webapi_verify_ssl()
    sid = ""

    with httpx.Client(timeout=timeout_s, verify=verify_ssl) as client:
        for method in ("get", "status"):
            params: dict[str, Any] = {
                "api": "SYNO.Core.Hardware.FanSpeed",
                "version": 1,
                "method": method,
            }
            if sid:
                params["_sid"] = sid

            payload, _status_code, _url, call_error = _webapi_call(
                client, base=base, path="entry.cgi", params=params,
            )
            if call_error:
                continue

            if payload.get("success"):
                data = payload.get("data", {})
                result["raw"] = data
                fans, fan_mode = _parse_webapi_fan_data(data)
                result["fans"] = fans
                result["fan_mode"] = fan_mode
                return result

            # Auth retry on failure
            error_code = _webapi_error_code(payload)
            if not sid and error_code in _WEBAPI_AUTH_RETRY_ERROR_CODES:
                sid, _login_error = _webapi_login(client, base)
                if sid:
                    result["auth_used"] = True
                    params["_sid"] = sid
                    payload, _status_code, _url, call_error = _webapi_call(
                        client, base=base, path="entry.cgi", params=params,
                    )
                    if not call_error and payload.get("success"):
                        data = payload.get("data", {})
                        result["raw"] = data
                        fans, fan_mode = _parse_webapi_fan_data(data)
                        result["fans"] = fans
                        result["fan_mode"] = fan_mode
                        return result

    result["error"] = result["error"] or "webapi_fan_data_unavailable"
    return result


def _set_fan_mode_webapi(mode: str, dry_run: bool = False) -> dict[str, Any]:
    """Try setting fan mode via SYNO.Core.Hardware.FanSpeed WebAPI."""
    result: dict[str, Any] = {
        "ok": False,
        "error": "",
        "raw": None,
        "auth_used": False,
    }
    if dry_run:
        result["error"] = "dry_run"
        return result

    info = _fetch_dsm_api_catalog(False)
    if not bool(info.get("reachable")):
        result["error"] = "webapi_unreachable"
        return result

    base = str(info.get("base", "")).strip()
    if not base:
        result["error"] = "webapi_base_missing"
        return result

    timeout_s = _webapi_timeout()
    verify_ssl = _webapi_verify_ssl()

    # DSM 7.3 uses dual_fan_speed with values like "coolfan", "quietfan", "fullfan"
    dsm_mode_map = {"quiet": "quietfan", "cool": "coolfan", "full": "fullfan"}
    dsm_value = dsm_mode_map.get(mode, f"{mode}fan")
    mode_params_variants = [
        {"dual_fan_speed": dsm_value},
        {"fan_mode": dsm_value},
        {"dual_fan_speed": mode},
        {"fan_mode": mode},
    ]

    with httpx.Client(timeout=timeout_s, verify=verify_ssl) as client:
        # Fan set typically requires auth
        sid, _login_error = _webapi_login(client, base)
        if not sid:
            result["error"] = _login_error or "webapi_login_failed"
            return result
        result["auth_used"] = True

        for extra_params in mode_params_variants:
            params: dict[str, Any] = {
                "api": "SYNO.Core.Hardware.FanSpeed",
                "version": 1,
                "method": "set",
                "_sid": sid,
                **extra_params,
            }
            payload, _status_code, _url, call_error = _webapi_call(
                client, base=base, path="entry.cgi", params=params,
            )
            if call_error:
                continue
            result["raw"] = payload
            if payload.get("success"):
                result["ok"] = True
                return result

    result["error"] = result["error"] or "webapi_fan_set_failed"
    return result


def set_fan_mode(mode: str, dry_run: bool = False) -> dict[str, Any]:
    """Set DSM fan profile mode (quiet/cool/full) via WebAPI, CLI fallback."""
    normalized = (mode or "").strip().lower()
    mode_aliases = {
        "quiet": "quiet",
        "leise": "quiet",
        "silent": "quiet",
        "cool": "cool",
        "kuehl": "cool",
        "kühl": "cool",
        "full": "full",
        "voll": "full",
    }
    selected = mode_aliases.get(normalized)
    if not selected:
        return {
            "ok": False,
            "mode": normalized or mode,
            "applied_mode": None,
            "message": "Ungueltiger Modus. Erlaubt: leise, kuehl, voll.",
            "attempts": [],
        }

    # Primary: try WebAPI
    webapi_result = _set_fan_mode_webapi(selected, dry_run)
    if webapi_result.get("ok"):
        return {
            "ok": True,
            "mode": normalized,
            "applied_mode": selected,
            "message": f"Lueftermodus auf '{selected}' gesetzt (WebAPI).",
            "attempts": [{"source": "webapi", **webapi_result}],
        }

    # Fallback: CLI via SSH
    commands = [
        f"/usr/syno/bin/synosystemctl --fan {selected}",
        f"/usr/syno/bin/synosystemctl fan-set {selected}",
        f"sudo /usr/syno/bin/synosystemctl --fan {selected}",
        f"sudo /usr/syno/bin/synosystemctl fan-set {selected}",
    ]

    attempts: list[dict[str, Any]] = []
    for command in commands:
        stdout, stderr = _execute_dsm_cmd(command, dry_run)
        ok = bool((stdout or "").strip()) and not bool((stderr or "").strip())
        if not ok and not stdout.strip() and not stderr.strip():
            # In local mode some commands return no output on success.
            ok = _integration_mode() == "local"
        attempts.append(
            {
                "command": command,
                "ok": ok,
                "stdout": _trim_probe_output(stdout),
                "stderr": _trim_probe_output(stderr),
            }
        )
        if ok:
            return {
                "ok": True,
                "mode": normalized,
                "applied_mode": selected,
                "message": f"Lueftermodus auf '{selected}' gesetzt.",
                "attempts": attempts,
            }

    return {
        "ok": False,
        "mode": normalized,
        "applied_mode": selected,
        "message": "Lueftermodus konnte nicht gesetzt werden.",
        "attempts": attempts,
    }


_SOURCE_INSIGHTS_CACHE: dict[str, Any] = {"ts": 0.0, "payload": None}
_SOURCE_INSIGHTS_CACHE_TTL_S = 120  # 2 minutes


def get_source_insights(
    hwmon_snapshot: dict[str, dict[str, float]] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    import time as _time

    now = _time.monotonic()
    cached = _SOURCE_INSIGHTS_CACHE.get("payload")
    if cached is not None and (now - float(_SOURCE_INSIGHTS_CACHE.get("ts", 0.0))) < _SOURCE_INSIGHTS_CACHE_TTL_S:
        return dict(cached)

    if hwmon_snapshot is None:
        hwmon_snapshot = _read_hwmon_snapshot(dry_run)

    webapi_info = _fetch_dsm_api_catalog(dry_run)
    backup_runs = _read_db_backup_runs(limit=10)
    backup_task = _detect_dsm_backup_task(dry_run, backup_runs)

    full_catalog = (
        list(webapi_info.get("catalog", [])) if isinstance(webapi_info.get("catalog"), list) else []
    )
    required_catalog, other_count = _split_required_catalog(full_catalog)

    snmp_snapshot = _read_snmp_snapshot(dry_run)
    docker_info = _collect_docker_containers_resolved(dry_run, webapi_info)

    insights: dict[str, Any] = {
        "hwmon": {
            "available": bool(hwmon_snapshot),
            "file_count": len(hwmon_snapshot),
            "files": sorted(hwmon_snapshot.keys()),
        },
        "sysfs": {
            "fan_input_count": 0,
            "fan_inputs": [],
        },
        "webapi": {
            **{k: v for k, v in webapi_info.items() if k != "catalog"},
            "required_api_count": len(required_catalog),
            "other_api_count": other_count,
            "catalog_required": required_catalog,
        },
        "snmp": {
            "enabled": bool(snmp_snapshot.get("enabled")),
            "reachable": bool(snmp_snapshot.get("reachable")),
            "host": snmp_snapshot.get("host"),
            "fan_count": len(snmp_snapshot.get("fan_rpm", {})),
            "fan_status_count": len(snmp_snapshot.get("fan_status", {})),
            "fan_status": snmp_snapshot.get("fan_status", {}),
            "disk_temp_count": len(snmp_snapshot.get("disk_temps", {})),
            "disk_smart_count": len(snmp_snapshot.get("disk_smart", {})),
            "system_info": snmp_snapshot.get("system_info", {}),
            "synology_system": snmp_snapshot.get("synology_system", {}),
            "disk_details": snmp_snapshot.get("disk_details", {}),
            "raid": snmp_snapshot.get("raid", {}),
            "interfaces": snmp_snapshot.get("interfaces", {}),
            "interface_count": len(snmp_snapshot.get("interfaces", {})),
            "raid_count": len(snmp_snapshot.get("raid", {})),
            "errors": snmp_snapshot.get("errors", [])[:5],
        },
        "network": _collect_open_ports(dry_run),
        "docker": {
            **docker_info,
            "links": _dsm_ui_links(),
        },
        "db_backup": {
            **backup_task,
            **backup_runs,
        },
        "probes": {},
    }

    sysfs_fans = _read_sysfs_fan_inputs(dry_run)
    insights["sysfs"] = {
        "fan_input_count": len(sysfs_fans),
        "fan_inputs": sorted(list(sysfs_fans.keys()))[:20],
    }

    # Run all probes in parallel to avoid sequential SSH overhead (~25 probes).
    from concurrent.futures import ThreadPoolExecutor, as_completed

    _probe_jobs: dict[str, tuple] = {
        "synodiskctl_status": ("cmd", "synodiskctl --status"),
        "synodiskctl_status_sudo": ("cmd", "sudo synodiskctl --status"),
        "hwmon_find": ("cmd", "find /run/hwmon /var/run/hwmon -maxdepth 2 -type f 2>/dev/null"),
        "hwmon_cpu_temperature_cat": ("cmd", "cat /run/hwmon/cpu_temperature.json 2>/dev/null"),
        "hwmon_hdd_backplane_cat": ("cmd", "cat /run/hwmon/hdd_backplane_status.json 2>/dev/null"),
        "sysfs_fan_find": ("cmd", "find /sys -type f -name 'fan*input' 2>/dev/null"),
        "hwmon_fan_file_find": ("cmd", "find /run/hwmon /var/run/hwmon -maxdepth 2 -type f -name '*fan*' 2>/dev/null"),
        "hwmon_rpm_file_find": ("cmd", "find /run/hwmon /var/run/hwmon -maxdepth 2 -type f -name '*rpm*' 2>/dev/null"),
        "hwmon_sys_fan_speed_cat": ("cmd", "cat /run/hwmon/sys_fan_speed_rpm.json 2>/dev/null"),
        "hwmon_sys_fan_speed_var_cat": ("cmd", "cat /var/run/hwmon/sys_fan_speed_rpm.json 2>/dev/null"),
        "synobios_help": ("cmd", "/usr/syno/bin/synobios --help"),
        "which_synodiskctl": ("cmd", "which synodiskctl"),
        "which_synobios": ("cmd", "which synobios"),
        "synosystemctl_fan": ("cmd", "/usr/syno/bin/synosystemctl --fan"),
        "synosystemctl_fan_get": ("cmd", "/usr/syno/bin/synosystemctl fan-get"),
        "webapi_fan_speed": ("fn", _read_fans_webapi),
        "sensors_cmd": ("cmd", "sensors"),
        "snmpwalk_fan_oid": ("cmd", "snmpwalk -v2c -c public 127.0.0.1 .1.3.6.1.4.1.6574.1.4"),
        "snmpwalk_fan_target": ("snmp", ".1.3.6.1.4.1.6574.1.4"),
        "snmpwalk_system_temp_target": ("snmp", ".1.3.6.1.4.1.6574.1.2"),
        "snmpwalk_disk_table_target": ("snmp", ".1.3.6.1.4.1.6574.2.1.1"),
        "snmpwalk_system_mib_target": ("snmp", ".1.3.6.1.2.1.1"),
        "snmpwalk_synology_system_target": ("snmp", ".1.3.6.1.4.1.6574.1"),
        "snmpwalk_raid_target": ("snmp", ".1.3.6.1.4.1.6574.3"),
        "snmpwalk_interfaces_target": ("snmp", ".1.3.6.1.2.1.2"),
        "db_backup_task_crontab": ("cmd", "(crontab -l 2>/dev/null; /usr/syno/bin/synoschedtask --get 2>/dev/null) | grep -E 'backup_db\\.sh|db-backup-cron\\.log|last_backup_status\\.json|bohub-data/backups/db' | head -n 8"),
        "db_backup_log_tail": ("cmd", "tail -n 10 /volume1/docker/bohub-data/logs/db-backup-cron.log 2>/dev/null"),
        "db_backup_status_json": ("cmd", "cat /volume1/docker/bohub-data/backups/db/last_backup_status.json 2>/dev/null"),
        "webapi_thermal_status_http": ("cmd", "curl -ksS --max-time 5 'http://127.0.0.1:5000/webapi/entry.cgi?api=SYNO.Core.Hardware.Thermal&version=1&method=status'"),
        "webapi_thermal_status_https": ("cmd", "curl -ksS --max-time 5 'https://127.0.0.1:5001/webapi/entry.cgi?api=SYNO.Core.Hardware.Thermal&version=1&method=status'"),
        "webapi_query_http": ("cmd", "wget -qO- --timeout=5 'http://127.0.0.1:5000/webapi/query.cgi?api=SYNO.API.Info&version=1&method=query&query=all'"),
        "webapi_query_https": ("cmd", "wget -qO- --timeout=5 'https://127.0.0.1:5001/webapi/query.cgi?api=SYNO.API.Info&version=1&method=query&query=all'"),
    }

    def _run_probe(name: str, spec: tuple) -> tuple[str, dict[str, Any]]:
        try:
            kind = spec[0]
            if kind == "cmd":
                return name, _probe_command(spec[1], dry_run)
            elif kind == "snmp":
                return name, _probe_snmp_oid(spec[1], dry_run)
            elif kind == "fn":
                return name, spec[1](dry_run)
            return name, {"error": f"unknown_probe_type_{kind}"}
        except Exception as exc:
            return name, {"error": str(exc), "ok": False}

    probes: dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(_run_probe, name, spec): name for name, spec in _probe_jobs.items()}
        for future in as_completed(futures):
            name, result = future.result()
            probes[name] = result

    insights["probes"] = probes
    _SOURCE_INSIGHTS_CACHE["payload"] = insights
    _SOURCE_INSIGHTS_CACHE["ts"] = _time.monotonic()
    return insights


def read_temperatures(
    dry_run: bool = False,
    hwmon_snapshot: dict[str, dict[str, float]] | None = None,
    snmp_snapshot: dict[str, Any] | None = None,
) -> list[DsmTemperature]:
    """Read all temperature sensors from NAS."""
    if _integration_mode() == "mock":
        results = _mock_temperatures()
        for r in results:
            _TEMPERATURE_HISTORY.append(r)
        return results

    results: list[DsmTemperature] = []
    now = datetime.utcnow()

    # CPU Temperatur via coretemp (Synology NAS via Docker Gateway - benoetigt sudo)
    try:
        stdout, _ = _execute_dsm_cmd(
            "sudo cat /sys/devices/platform/coretemp.0/temp*_input", dry_run
        )
        if stdout:
            lines = stdout.strip().split("\n")
            for idx, line in enumerate(lines):
                try:
                    temp_milli = int(line.strip())
                    temp_c = temp_milli / 1000.0
                    # temp2=Core0, temp3=Core1, temp4=Core2, temp5=Core3
                    core_idx = idx
                    sensor_name = f"CPU Core {core_idx}" if idx > 0 else "CPU Package"
                    status = _evaluate_temp_status(temp_c, "cpu")
                    reading = DsmTemperature(
                        sensor_id=f"coretemp_{idx}",
                        sensor_name=sensor_name,
                        temperature_c=temp_c,
                        status=status,
                        timestamp=now,
                    )
                    results.append(reading)
                    _TEMPERATURE_HISTORY.append(reading)
                except ValueError:
                    pass
    except Exception:
        pass

    # HDD temperatures via synodiskctl
    for command in ("synodiskctl --status", "sudo synodiskctl --status"):
        try:
            stdout, _ = _execute_dsm_cmd(command, dry_run)
            if not stdout:
                continue
            hdd_pattern = re.compile(r"([a-zA-Z0-9_:/.-]+)\s+.*?(\d+)\s*C")
            found = False
            for match in hdd_pattern.finditer(stdout):
                disk_id = match.group(1)
                temp_c = float(match.group(2))
                status = _evaluate_temp_status(temp_c, "hdd")
                reading = DsmTemperature(
                    sensor_id=f"hdd_{disk_id}",
                    sensor_name=f"HDD {disk_id}",
                    temperature_c=temp_c,
                    status=status,
                    timestamp=now,
                )
                results.append(reading)
                _TEMPERATURE_HISTORY.append(reading)
                found = True
            if found:
                break
        except Exception:
            continue

    if hwmon_snapshot is None:
        hwmon_snapshot = _read_hwmon_snapshot(dry_run)
    hwmon_temps = _temperatures_from_hwmon(hwmon_snapshot, now)
    existing_ids = {item.sensor_id for item in results}
    for reading in hwmon_temps:
        if reading.sensor_id in existing_ids:
            continue
        results.append(reading)
        _TEMPERATURE_HISTORY.append(reading)

    if snmp_snapshot is None:
        snmp_snapshot = _read_snmp_snapshot(dry_run)
    if snmp_snapshot.get("reachable"):
        if snmp_snapshot.get("system_temp_c") is not None:
            temp_c = float(snmp_snapshot["system_temp_c"])
            sensor_id = "snmp_system_temp"
            if sensor_id not in existing_ids:
                reading = DsmTemperature(
                    sensor_id=sensor_id,
                    sensor_name="SNMP System Temperature",
                    temperature_c=temp_c,
                    status=_evaluate_temp_status(temp_c, "system"),
                    timestamp=now,
                )
                results.append(reading)
                _TEMPERATURE_HISTORY.append(reading)
                existing_ids.add(sensor_id)

        for disk_id, temp_raw in (snmp_snapshot.get("disk_temps") or {}).items():
            try:
                temp_c = float(temp_raw)
            except (TypeError, ValueError):
                continue
            sensor_id = f"snmp_{disk_id}"
            if sensor_id in existing_ids:
                continue
            reading = DsmTemperature(
                sensor_id=sensor_id,
                sensor_name=f"SNMP {disk_id.upper()}",
                temperature_c=temp_c,
                status=_evaluate_temp_status(temp_c, "hdd"),
                timestamp=now,
            )
            results.append(reading)
            _TEMPERATURE_HISTORY.append(reading)
            existing_ids.add(sensor_id)

    return results


def read_fans(
    dry_run: bool = False,
    hwmon_snapshot: dict[str, dict[str, float]] | None = None,
    snmp_snapshot: dict[str, Any] | None = None,
) -> list[DsmFanReading]:
    """Read all fan RPM sensors from NAS."""
    if _integration_mode() == "mock":
        results = _mock_fans()
        for r in results:
            _FAN_HISTORY.append(r)
        return results

    results: list[DsmFanReading] = []
    now = datetime.utcnow()

    # Method A: sysfs fan*_input
    sysfs_fans = _read_sysfs_fan_inputs(dry_run)
    for idx, (path, rpm) in enumerate(sorted(sysfs_fans.items()), start=1):
        reading = DsmFanReading(
            fan_id=re.sub(r"[^a-z0-9_]+", "_", f"sysfs_{path}".lower()),
            fan_name=f"sysfs fan {idx}",
            rpm=rpm,
            timestamp=now,
        )
        results.append(reading)
        _FAN_HISTORY.append(reading)

    # Method B: synosystemctl
    syno_fans = _read_synosystemctl_fans(dry_run)
    existing_ids = {item.fan_id for item in results}
    for fan_name, rpm in sorted(syno_fans.items()):
        fan_id = re.sub(r"[^a-z0-9_]+", "_", f"syno_{fan_name}")
        if fan_id in existing_ids:
            continue
        reading = DsmFanReading(
            fan_id=fan_id,
            fan_name=f"syno {fan_name}",
            rpm=rpm,
            timestamp=now,
        )
        results.append(reading)
        _FAN_HISTORY.append(reading)
        existing_ids.add(fan_id)

    # Method C: sensors
    sensors_fans = _read_sensors_fans(dry_run)
    for fan_name, rpm in sorted(sensors_fans.items()):
        fan_id = re.sub(r"[^a-z0-9_]+", "_", f"sensors_{fan_name}")
        if fan_id in existing_ids:
            continue
        reading = DsmFanReading(
            fan_id=fan_id,
            fan_name=f"sensors {fan_name}",
            rpm=rpm,
            timestamp=now,
        )
        results.append(reading)
        _FAN_HISTORY.append(reading)
        existing_ids.add(fan_id)

    if hwmon_snapshot is None:
        hwmon_snapshot = _read_hwmon_snapshot(dry_run)
    hwmon_fans = _fans_from_hwmon(hwmon_snapshot, now)
    existing_ids = {item.fan_id for item in results}
    for reading in hwmon_fans:
        if reading.fan_id in existing_ids:
            continue
        results.append(reading)
        _FAN_HISTORY.append(reading)
        existing_ids.add(reading.fan_id)

    if snmp_snapshot is None:
        snmp_snapshot = _read_snmp_snapshot(dry_run)
    for fan_id, rpm_raw in (snmp_snapshot.get("fan_rpm") or {}).items():
        try:
            rpm = int(rpm_raw)
        except (TypeError, ValueError):
            continue
        normalized_id = re.sub(r"[^a-z0-9_]+", "_", f"snmp_{fan_id}")
        if normalized_id in existing_ids:
            continue
        reading = DsmFanReading(
            fan_id=normalized_id,
            fan_name=f"snmp {fan_id}",
            rpm=rpm,
            timestamp=now,
        )
        results.append(reading)
        _FAN_HISTORY.append(reading)
        existing_ids.add(normalized_id)

    # Method E: WebAPI (SYNO.Core.Hardware.FanSpeed)
    existing_ids = {item.fan_id for item in results}
    webapi_fans = _read_fans_webapi(dry_run)
    for fan_id, rpm in (webapi_fans.get("fans") or {}).items():
        normalized_id = re.sub(r"[^a-z0-9_]+", "_", f"webapi_{fan_id}")
        if normalized_id in existing_ids:
            continue
        reading = DsmFanReading(
            fan_id=normalized_id,
            fan_name=f"webapi {fan_id}",
            rpm=rpm,
            timestamp=now,
        )
        results.append(reading)
        _FAN_HISTORY.append(reading)
        existing_ids.add(normalized_id)

    return results


def get_hardware_overview(dry_run: bool = False) -> DsmHardwareOverview:
    """Get complete hardware health overview."""
    hwmon_snapshot = _read_hwmon_snapshot(dry_run)
    snmp_snapshot = _read_snmp_snapshot(dry_run)
    temperatures = read_temperatures(dry_run, hwmon_snapshot, snmp_snapshot)
    fans = read_fans(dry_run, hwmon_snapshot, snmp_snapshot)

    cpu_temp = None
    system_temp = None
    hdd_temps: dict[str, float] = {}
    smart: dict[str, str] = {}

    for temp in temperatures:
        if "CPU" in temp.sensor_name:
            cpu_temp = temp.temperature_c
        elif "System" in temp.sensor_name and system_temp is None:
            system_temp = temp.temperature_c
        elif "HDD" in temp.sensor_name:
            hdd_temps[temp.sensor_id] = temp.temperature_c

    for disk_id, disk_temp in (snmp_snapshot.get("disk_temps") or {}).items():
        try:
            hdd_temps.setdefault(disk_id, float(disk_temp))
        except (TypeError, ValueError):
            continue
    for disk_id, state in (snmp_snapshot.get("disk_smart") or {}).items():
        smart[disk_id] = str(state)

    # Determine overall status
    overall = DsmAlertLevel.INFO
    for temp in temperatures:
        if temp.status == DsmAlertLevel.CRITICAL:
            overall = DsmAlertLevel.CRITICAL
            break
        if temp.status == DsmAlertLevel.WARNING and overall != DsmAlertLevel.CRITICAL:
            overall = DsmAlertLevel.WARNING

    return DsmHardwareOverview(
        temperatures=temperatures,
        fans=fans,
        cpu_temp_c=cpu_temp,
        system_temp_c=system_temp,
        hdd_temps=hdd_temps,
        smart=smart,
        hwmon=hwmon_snapshot,
        overall_status=overall,
    )


def get_temperature_history() -> list[DsmTemperature]:
    """Return temperature history for trend analysis."""
    return list(_TEMPERATURE_HISTORY)


def get_fan_history() -> list[DsmFanReading]:
    """Return fan RPM history for dust analysis."""
    return list(_FAN_HISTORY)
