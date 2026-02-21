from __future__ import annotations

from datetime import datetime, timedelta
from random import randint
from time import monotonic

from app.models.fritzbox import (
    FritzDevice,
    FritzDslStats,
    FritzGuestWlanState,
    FritzOverview,
    FritzStatus,
    FritzTraffic,
    FritzWlanNetwork,
)
from app.services.fritzbox_callmonitor import ingest_call, list_calls, prune_calls
from app.services.fritzbox_smarthome import list_smarthome_devices
from app.services.settings_service import get_settings
from app.core.settings import read_secret_file, settings
from urllib.parse import quote
from urllib.parse import urlparse, urlunparse

from app.services.fritz_tr064 import FritzTr064Client

import httpx
import xml.etree.ElementTree as ET
from time import sleep
from urllib.parse import urljoin

_DEVICES: list[FritzDevice] = [
    FritzDevice(mac="AA:BB:CC:DD:EE:01", ip="192.168.178.20", name="Desktop-PC", active=True, interface="LAN"),
    FritzDevice(mac="AA:BB:CC:DD:EE:02", ip="192.168.178.21", name="Laptop", active=True, interface="WLAN"),
    FritzDevice(mac="AA:BB:CC:DD:EE:03", ip="192.168.178.200", name="Synology-NAS", active=True, interface="LAN"),
    FritzDevice(mac="AA:BB:CC:DD:EE:04", ip="192.168.178.31", name="Smartphone", active=False, interface="WLAN"),
]
_GUEST_WLAN = FritzGuestWlanState(enabled=False, ssid="FRITZ!Box Gast")
_WPS_ACTIVE_UNTIL: datetime | None = None
_WPS_LAST_PIN: str | None = None


def _fritz_settings() -> dict:
    try:
        return get_settings("fritzbox")
    except ValueError:
        return {}


def _integration_mode() -> str:
    cfg = _fritz_settings()
    return str(cfg.get("integration") or "mock").strip().lower()


def _normalize_tr064_base_url(base_url: str) -> str:
    """
    TR-064 is typically exposed on port 49000 (HTTP) or 49443 (HTTPS), not on the UI port 80/443.
    Users usually configure fritzbox.url as the UI URL (e.g. http://192.168.178.1),
    so we adapt to the TR-064 default ports unless an explicit port is provided.
    """
    raw = (base_url or "").strip()
    if not raw:
        return raw
    parsed = urlparse(raw if "://" in raw else f"http://{raw}")
    scheme = (parsed.scheme or "http").lower()
    host = parsed.hostname or parsed.path  # urlparse puts bare hosts into .path sometimes
    if not host:
        return raw
    port = parsed.port
    if port is None:
        port = 49443 if scheme == "https" else 49000
    return urlunparse((scheme, f"{host}:{port}", "/", "", "", ""))


def _build_tr064() -> FritzTr064Client:
    cfg = _fritz_settings()
    base_url = str(cfg.get("url") or "http://192.168.178.1").strip()
    tr064_base_url = _normalize_tr064_base_url(base_url)
    username = str(cfg.get("username") or "").strip()
    secret_ref = str(cfg.get("password_secret") or "").strip()
    password = str(read_secret_file(secret_ref) or "").strip() if secret_ref else ""
    if not tr064_base_url or not username or not password:
        raise RuntimeError("FritzBox TR-064 requires url + username + password_secret")
    # FritzBox HTTPS TR-064 uses a self-signed cert in most setups.
    verify_tls = not tr064_base_url.lower().startswith("https://")
    return FritzTr064Client(
        base_url=tr064_base_url,
        username=username,
        password=password,
        timeout_s=8.0,
        verify_tls=verify_tls,
    )


def get_status() -> FritzStatus:
    settings = _fritz_settings()
    return FritzStatus(
        connected=True,
        host=str(settings.get("url", "http://192.168.178.1")),
        model="FRITZ!Box 7590 AX",
        firmware="8.10",
        uptime_seconds=987654,
        external_ip="84.164.27.10",
        internet_online=True,
    )


def get_traffic() -> FritzTraffic:
    return FritzTraffic(
        bytes_sent=2_149_123_222,
        bytes_received=8_451_923_771,
        packets_sent=19_210_333,
        packets_received=51_720_888,
        current_bandwidth_down_mbit=round(62 + randint(-5, 5) * 0.7, 1),
        current_bandwidth_up_mbit=round(21 + randint(-3, 3) * 0.4, 1),
    )


def _get_devices_mock() -> list[FritzDevice]:
    now = datetime.utcnow()
    devices: list[FritzDevice] = []
    for item in _DEVICES:
        active = item.active
        if item.interface == "WLAN" and item.name == "Smartphone":
            active = datetime.utcnow().minute % 2 == 0
        devices.append(item.model_copy(update={"active": active, "last_seen": now if active else item.last_seen}))
    return devices


def get_devices() -> list[FritzDevice]:
    if _integration_mode() == "tr064":
        # Preserve old behavior: return full list (best-effort) but don't break the UI on TR-064 errors.
        try:
            # Keep overview fast: a partial list is enough for counts/cards.
            return get_devices_filtered(limit=256, active_only=False)
        except Exception:
            return _get_devices_mock()
    return _get_devices_mock()


def _parse_hosts_list_xml(xml_text: str) -> list[dict[str, str]]:
    root = ET.fromstring(xml_text)
    items: list[dict[str, str]] = []
    for elem in root.iter():
        tag = elem.tag.split("}", 1)[-1] if "}" in elem.tag else elem.tag
        if tag.lower() != "item":
            continue
        data: dict[str, str] = {}
        for child in list(elem):
            ctag = child.tag.split("}", 1)[-1] if "}" in child.tag else child.tag
            if child.text is None:
                continue
            data[ctag] = child.text.strip()
        if data:
            items.append(data)
    return items


def get_devices_filtered(limit: int = 50, active_only: bool = True) -> list[FritzDevice]:
    """
    Faster TR-064 device listing.

    For FritzOS, enumerating Hosts via GetGenericHostEntry is very slow (1 SOAP call per entry).
    Prefer AVM Hosts list (GetHostListPath) which returns all hosts in one XML file.
    """
    lim = max(1, min(int(limit or 50), 500))

    if _integration_mode() == "tr064":
        cfg = _fritz_settings()
        base_url = str(cfg.get("url") or "http://192.168.178.1").strip()
        tr064_base = _normalize_tr064_base_url(base_url)
        username = str(cfg.get("username") or "").strip()
        secret_ref = str(cfg.get("password_secret") or "").strip()
        password = str(read_secret_file(secret_ref) or "").strip() if secret_ref else ""
        verify_tls = not tr064_base.lower().startswith("https://")

        try:
            client = _build_tr064()
            now = datetime.utcnow()

            # 1) Preferred: AVM hostlist (single HTTP GET).
            try:
                out = client.call("urn:avm-de:service:Hosts:1", "GetHostListPath", {})
                path = str(out.get("NewHostListPath", "")).strip()
                if path:
                    url = path if path.lower().startswith("http") else urljoin(tr064_base.rstrip("/") + "/", path.lstrip("/"))
                    with httpx.Client(
                        timeout=8.0,
                        verify=verify_tls,
                        auth=httpx.DigestAuth(username, password),
                        follow_redirects=True,
                    ) as hc:
                        resp = hc.get(url)
                        resp.raise_for_status()
                    raw = _parse_hosts_list_xml(resp.text)
                    devices: list[FritzDevice] = []
                    for idx, item in enumerate(raw):
                        ip = (item.get("IPAddress") or item.get("NewIPAddress") or "").strip() or "0.0.0.0"
                        mac = (item.get("MACAddress") or item.get("NewMACAddress") or "").strip() or f"unknown-{idx}"
                        name = (item.get("HostName") or item.get("NewHostName") or "").strip() or mac
                        active = str(item.get("Active") or item.get("NewActive") or "0").strip() in {"1", "true", "True"}
                        if active_only and not active:
                            continue
                        interface = (item.get("InterfaceType") or item.get("NewInterfaceType") or "").strip() or "unknown"
                        devices.append(
                            FritzDevice(
                                mac=mac,
                                ip=ip,
                                name=name,
                                active=active,
                                interface=interface,
                                first_seen=now,
                                last_seen=now,
                            )
                        )
                        if len(devices) >= lim:
                            break
                    if devices:
                        return devices
            except Exception:
                # Fall back to slow enumeration below.
                pass

            # 2) Fallback: slow enumeration, but stop early once we have enough results.
            out = client.call("urn:dslforum-org:service:Hosts:1", "GetHostNumberOfEntries", {})
            count = int(out.get("NewHostNumberOfEntries", "0") or "0")
            items: list[FritzDevice] = []
            deadline = monotonic() + 12.0
            for idx in range(max(0, min(count, 1024))):
                if monotonic() > deadline:
                    break
                entry = client.call(
                    "urn:dslforum-org:service:Hosts:1",
                    "GetGenericHostEntry",
                    {"NewIndex": idx},
                )
                active = str(entry.get("NewActive", "0")).strip() in {"1", "true", "True"}
                if active_only and not active:
                    continue
                ip = str(entry.get("NewIPAddress", "")).strip() or "0.0.0.0"
                mac = str(entry.get("NewMACAddress", "")).strip() or f"unknown-{idx}"
                name = str(entry.get("NewHostName", "")).strip() or mac
                interface = str(entry.get("NewInterfaceType", "")).strip() or "unknown"
                items.append(
                    FritzDevice(
                        mac=mac,
                        ip=ip,
                        name=name,
                        active=active,
                        interface=interface,
                        first_seen=now,
                        last_seen=now,
                    )
                )
                if len(items) >= lim:
                    break
            if items:
                return items
        except Exception:
            # If TR-064 is slow/broken, degrade gracefully so the page still loads.
            pass

    # Mock path: apply filters as well.
    devices = _get_devices_mock()
    filtered = [d for d in devices if (d.active or not active_only)]
    return filtered[:lim]


def get_wlan() -> list[FritzWlanNetwork]:
    global _GUEST_WLAN
    cfg = _fritz_settings()
    guest = cfg.get("guest_wlan", {}) or {}
    guest_ssid = str(guest.get("ssid") or _GUEST_WLAN.ssid or "FRITZ!Box Gast")

    if _integration_mode() == "tr064":
        try:
            client = _build_tr064()
            services = client.discover_services()
            wlan_services = sorted(
                [stype for stype in services.keys() if ":service:WLANConfiguration:" in stype],
                key=lambda t: int(t.rsplit(":", 1)[-1]) if t.rsplit(":", 1)[-1].isdigit() else 0,
            )
            networks: list[FritzWlanNetwork] = []
            for stype in wlan_services:
                info = client.call(stype, "GetInfo", {})
                ssid = str(info.get("NewSSID", "")).strip()
                enabled = str(info.get("NewEnable", "0")).strip() in {"1", "true", "True"}
                networks.append(
                    FritzWlanNetwork(
                        ssid=ssid or "WLAN",
                        enabled=enabled,
                        channel=int(str(info.get("NewChannel", "0") or "0") or "0"),
                        band="unknown",
                    )
                )
            if networks:
                for idx, net in enumerate(networks):
                    band = "2.4GHz" if idx == 0 else "5GHz"
                    if net.ssid == guest_ssid or "gast" in net.ssid.lower():
                        band = "5GHz"
                        _GUEST_WLAN = _GUEST_WLAN.model_copy(update={"enabled": net.enabled, "ssid": net.ssid})
                    channel = net.channel or (6 if band.startswith("2.4") else 44)
                    networks[idx] = net.model_copy(update={"band": band, "channel": channel})
                return networks[:3]
        except Exception:
            pass

    return [
        FritzWlanNetwork(ssid="BOHUB-2G", enabled=True, channel=6, band="2.4GHz"),
        FritzWlanNetwork(ssid="BOHUB-5G", enabled=True, channel=44, band="5GHz"),
        FritzWlanNetwork(ssid=guest_ssid, enabled=_GUEST_WLAN.enabled, channel=44, band="5GHz"),
    ]


def get_dsl() -> FritzDslStats:
    return FritzDslStats(
        downstream_mbit=273.9,
        upstream_mbit=52.5,
        noise_margin_db=8.2,
        crc_errors=17,
        vectoring=True,
    )


def get_guest_wlan() -> FritzGuestWlanState:
    global _GUEST_WLAN
    if _integration_mode() == "tr064":
        client = _build_tr064()
        services = client.discover_services()
        guest_service = "urn:avm-de:service:X_AVM-DE_GuestWLAN:1"
        if guest_service in services:
            info = client.call(guest_service, "GetInfo", {})
            enabled = str(info.get("NewEnable", "0")).strip() in {"1", "true", "True"}
            ssid = str(info.get("NewSSID", "")).strip() or _GUEST_WLAN.ssid
            _GUEST_WLAN = _GUEST_WLAN.model_copy(update={"enabled": enabled, "ssid": ssid})
    return _GUEST_WLAN


def get_guest_wlan_credentials() -> dict:
    settings = _fritz_settings()
    guest = settings.get("guest_wlan", {}) or {}
    ssid = str(guest.get("ssid") or _GUEST_WLAN.ssid or "FRITZ!Box Gast")
    security = str(guest.get("security") or "WPA2")
    secret_ref = str(guest.get("password_secret") or "").strip()
    password = str(read_secret_file(secret_ref) or "").strip() if secret_ref else ""

    # Band ist nur Anzeige; versuchen aus dem WLAN-Snapshot zu holen.
    band = "5GHz"
    try:
        networks = get_wlan()
        for item in networks:
            if item.ssid == ssid or "gast" in item.ssid.lower():
                band = item.band
                break
    except Exception:
        band = "5GHz"

    wifi_qr_payload = f"WIFI:T:{security};S:{ssid};P:{password};H:false;;"
    qr_url = f"https://quickchart.io/qr?size=200&text={quote(wifi_qr_payload)}"

    return {
        "ssid": ssid,
        "band": band,
        "security": security,
        "password": password,
        "qr_url": qr_url,
    }


def set_guest_wlan(enabled: bool, changed_by: str = "admin") -> FritzGuestWlanState:
    global _GUEST_WLAN
    if _integration_mode() == "tr064":
        cfg = _fritz_settings()
        guest_cfg = cfg.get("guest_wlan", {}) or {}
        target_ssid = str(guest_cfg.get("ssid") or _GUEST_WLAN.ssid or "FRITZ!Box Gast").strip()

        client = _build_tr064()
        services = client.discover_services()

        # Prefer dedicated AVM Guest WLAN service if present.
        guest_service = "urn:avm-de:service:X_AVM-DE_GuestWLAN:1"
        if guest_service in services:
            client.call(guest_service, "SetEnable", {"NewEnable": "1" if enabled else "0"})
            info = client.call(guest_service, "GetInfo", {})
            ssid = str(info.get("NewSSID", "")).strip() or target_ssid
            _GUEST_WLAN = _GUEST_WLAN.model_copy(
                update={
                    "enabled": enabled,
                    "ssid": ssid,
                    "changed_at": datetime.utcnow(),
                    "changed_by": changed_by,
                }
            )
            return _GUEST_WLAN

        # Fallback: find the matching WLANConfiguration instance.
        wlan_services = sorted(
            [stype for stype in services.keys() if ":service:WLANConfiguration:" in stype],
            key=lambda t: int(t.rsplit(":", 1)[-1]) if t.rsplit(":", 1)[-1].isdigit() else 0,
            reverse=True,
        )
        chosen: str | None = None
        for stype in wlan_services:
            info = client.call(stype, "GetInfo", {})
            ssid = str(info.get("NewSSID", "")).strip()
            if not ssid:
                continue
            if ssid == target_ssid or "gast" in ssid.lower() or "guest" in ssid.lower():
                chosen = stype
                target_ssid = ssid
                break
        if not chosen:
            for stype in wlan_services:
                if stype.endswith(":3"):
                    chosen = stype
                    break
        if not chosen:
            raise RuntimeError("TR-064: Could not locate guest WLAN service (X_AVM-DE_GuestWLAN / WLANConfiguration)")

        client.call(chosen, "SetEnable", {"NewEnable": "1" if enabled else "0"})
        _GUEST_WLAN = _GUEST_WLAN.model_copy(
            update={
                "enabled": enabled,
                "ssid": target_ssid,
                "changed_at": datetime.utcnow(),
                "changed_by": changed_by,
            }
        )
        return _GUEST_WLAN
    _GUEST_WLAN = _GUEST_WLAN.model_copy(
        update={"enabled": enabled, "changed_at": datetime.utcnow(), "changed_by": changed_by}
    )
    return _GUEST_WLAN


def simulate_scan() -> dict:
    now = datetime.utcnow()
    ingest_call(
        call_type="incoming",
        caller="+491711112233",
        called="+49621987654",
        duration_seconds=randint(0, 420),
        timestamp=now - timedelta(minutes=2),
    )
    ingest_call(
        call_type="missed",
        caller="+492211004400",
        called="+49621987654",
        duration_seconds=0,
        timestamp=now - timedelta(minutes=1),
    )
    return {
        "scanned_at": now.isoformat(),
        "devices_seen": sum(1 for item in get_devices() if item.active),
        "calls_cached": len(list_calls(limit=200)),
    }


def start_wps(changed_by: str = "admin", duration_seconds: int = 120) -> dict:
    global _WPS_ACTIVE_UNTIL, _WPS_LAST_PIN
    if _integration_mode() == "tr064":
        client = _build_tr064()
        services = client.discover_services()
        wlan_services = sorted(
            [stype for stype in services.keys() if ":service:WLANConfiguration:" in stype],
            key=lambda t: int(t.rsplit(":", 1)[-1]) if t.rsplit(":", 1)[-1].isdigit() else 0,
        )
        if not wlan_services:
            raise RuntimeError("TR-064: no WLANConfiguration service found for WPS")

        last_exc: Exception | None = None
        started_service: str | None = None
        wps_status: str | None = None
        last_state: dict[str, str] | None = None
        for stype in wlan_services:
            try:
                client.call(stype, "X_AVM-DE_SetWPSEnable", {"NewX_AVM-DE_WPSEnable": "1"})
                result = client.call(stype, "X_AVM-DE_SetWPSConfig", {"NewX_AVM-DE_WPSMode": "pbc"})
                # Some boxes need a short delay before GetWPSInfo flips to active.
                started = False
                for _ in range(4):
                    info = client.call(stype, "X_AVM-DE_GetWPSInfo", {})
                    mode = str(info.get("NewX_AVM-DE_WPSMode", "")).strip().lower()
                    status = str(
                        info.get("NewX_AVM-DE_WPSStatus", result.get("NewX_AVM-DE_WPSStatus", "unknown"))
                    ).strip().lower()
                    last_state = {"service": stype, "mode": mode, "status": status}
                    if status == "active" or mode == "pbc":
                        wps_status = status or "active"
                        started_service = stype
                        started = True
                        break
                    sleep(0.35)
                if started:
                    break
            except Exception as exc:
                last_exc = exc
                continue
        if not started_service:
            detail = f"last_state={last_state}" if last_state else f"last_exc={last_exc}"
            raise RuntimeError(f"TR-064 WPS start failed on all WLAN services ({detail})")

        # FritzBox usually keeps WPS active for ~120s after start.
        now = datetime.utcnow()
        _WPS_ACTIVE_UNTIL = now + timedelta(seconds=max(30, duration_seconds))
        _WPS_LAST_PIN = None
        return {
            "started": True,
            "started_by": changed_by,
            "service": started_service,
            "wps_status": wps_status or "active",
            "expires_at": _WPS_ACTIVE_UNTIL.isoformat(),
            "duration_seconds": duration_seconds,
        }

    now = datetime.utcnow()
    _WPS_ACTIVE_UNTIL = now + timedelta(seconds=max(30, duration_seconds))
    _WPS_LAST_PIN = f"{randint(10000000, 99999999)}"
    return {
        "started": True,
        "started_by": changed_by,
        "expires_at": _WPS_ACTIVE_UNTIL.isoformat(),
        "pin": _WPS_LAST_PIN,
        "duration_seconds": duration_seconds,
    }


def get_wps_status() -> dict:
    if _integration_mode() == "tr064":
        client = _build_tr064()
        services = client.discover_services()
        wlan_services = sorted(
            [stype for stype in services.keys() if ":service:WLANConfiguration:" in stype],
            key=lambda t: int(t.rsplit(":", 1)[-1]) if t.rsplit(":", 1)[-1].isdigit() else 0,
        )
        statuses: list[dict[str, str]] = []
        active_any = False
        for stype in wlan_services:
            try:
                info = client.call(stype, "X_AVM-DE_GetWPSInfo", {})
                mode = str(info.get("NewX_AVM-DE_WPSMode", "")).strip().lower()
                status = str(info.get("NewX_AVM-DE_WPSStatus", "")).strip().lower()
                statuses.append({"service": stype, "mode": mode, "status": status})
                if status == "active" or mode == "pbc":
                    active_any = True
            except Exception:
                continue
        now = datetime.utcnow()
        remaining = int((_WPS_ACTIVE_UNTIL - now).total_seconds()) if _WPS_ACTIVE_UNTIL else 0
        if not active_any:
            remaining = 0
        return {
            "active": active_any,
            "expires_at": _WPS_ACTIVE_UNTIL.isoformat() if _WPS_ACTIVE_UNTIL and active_any else None,
            "remaining_seconds": max(0, remaining),
            "pin": None,
            "services": statuses,
        }

    now = datetime.utcnow()
    active = _WPS_ACTIVE_UNTIL is not None and now < _WPS_ACTIVE_UNTIL
    remaining = int((_WPS_ACTIVE_UNTIL - now).total_seconds()) if active and _WPS_ACTIVE_UNTIL else 0
    return {
        "active": active,
        "expires_at": _WPS_ACTIVE_UNTIL.isoformat() if _WPS_ACTIVE_UNTIL else None,
        "remaining_seconds": max(0, remaining),
        "pin": _WPS_LAST_PIN if active else None,
    }


def cleanup_retention() -> dict:
    settings = _fritz_settings()
    retention = int(settings.get("retention", {}).get("call_history", 365))
    deleted = prune_calls(retention_days=retention)
    return {"retention_days": retention, "calls_deleted": deleted}


def get_overview() -> FritzOverview:
    status = get_status()
    traffic = get_traffic()
    devices = get_devices()
    calls = list_calls(limit=50)
    # Dev-Fallback: wenn noch nie gescannt wurde, seed mit einem kleinen Snapshot
    # damit UI nicht leer wirkt.
    if settings.environment.lower() == "dev" and not calls:
        simulate_scan()
        calls = list_calls(limit=50)
    smart_home = list_smarthome_devices()
    guest_enabled = _GUEST_WLAN.enabled
    try:
        guest_enabled = get_guest_wlan().enabled
    except Exception:
        # Do not fail the whole overview if the router blocks TR-064 temporarily.
        guest_enabled = _GUEST_WLAN.enabled
    return FritzOverview(
        status=status,
        traffic=traffic,
        devices_online=sum(1 for item in devices if item.active),
        devices_total=len(devices),
        recent_calls=len(calls),
        guest_wlan_enabled=guest_enabled,
        smarthome_devices=len(smart_home),
    )
