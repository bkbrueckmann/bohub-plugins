from __future__ import annotations

import asyncio
import time
from datetime import datetime

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_security_logger
from app.models.knowledge import NetworkDevice
from app.services.fritzbox_service import get_devices_filtered
from app.services.network_scanner import run_network_scan

security_log = get_security_logger()

OUI_MAP: dict[str, tuple[str, str, str]] = {
    "3C:22:FB": ("Apple", "iPhone/iPad", "Mobilgerät"),
    "F0:18:98": ("Apple", "MacBook/iMac", "Server"),
    "D8:96:95": ("Apple", "Apple TV", "Medien"),
    "28:CF:E9": ("Samsung", "Smartphone/Tablet", "Mobilgerät"),
    "44:65:0D": ("Samsung", "Smart TV", "Medien"),
    "3C:5A:B4": ("Google", "Chromecast/Nest", "Smart Home"),
    "F4:F5:D8": ("Amazon", "Echo/Fire TV", "Smart Home"),
    "00:11:32": ("Synology", "DiskStation", "NAS"),
    "24:5A:4C": ("Synology", "DiskStation", "NAS"),
    "DC:53:7C": ("AVM", "FRITZ!Box", "Router"),
    "84:16:F9": ("AVM", "FRITZ!Repeater", "Netzwerk"),
    "B8:27:EB": ("Raspberry Pi", "Single Board Computer", "IoT"),
    "DC:A6:32": ("Raspberry Pi", "Single Board Computer", "IoT"),
    "50:C7:BF": ("TP-Link", "Router/Switch", "Netzwerk"),
    "70:4F:57": ("TP-Link", "Smart Plug", "Smart Home"),
    "60:01:94": ("Shelly", "Smart Relay", "Smart Home"),
    "EC:B5:FA": ("Philips", "Hue Bridge", "Smart Home"),
    "34:7E:5C": ("Sonos", "Speaker", "Medien"),
    "44:65:0D": ("Xiaomi", "IoT Device", "IoT"),
    "24:6F:28": ("Espressif", "ESP32/ESP8266", "IoT"),
    "C8:C9:A3": ("Tuya", "Smart Device", "Smart Home"),
    "00:1A:79": ("Intel", "PC/Laptop", "Server"),
    "E0:91:F5": ("Intel", "PC/Laptop", "Server"),
    "00:80:92": ("Drucker", "Netzwerkdrucker", "Drucker"),
    "A4:8E:5D": ("Kamera", "IP-Kamera", "Kamera"),
}

VENDOR_SOURCES: dict[str, list[dict[str, str]]] = {
    "apple": [
        {"url": "https://support.apple.com/de-de", "label": "Apple Support"},
    ],
    "avm": [
        {"url": "https://avm.de/service/", "label": "AVM Service"},
    ],
    "synology": [
        {"url": "https://kb.synology.com/de-de", "label": "Synology Knowledge Center"},
    ],
    "shelly": [
        {"url": "https://shelly-api-docs.shelly.cloud/", "label": "Shelly API Docs"},
    ],
    "tp-link": [
        {"url": "https://www.tp-link.com/de/support/", "label": "TP-Link Support"},
    ],
    "google": [
        {"url": "https://support.google.com/googlenest/", "label": "Google Nest Hilfe"},
    ],
    "amazon": [
        {"url": "https://www.amazon.de/gp/help/customer/display.html", "label": "Amazon Hilfe"},
    ],
    "philips": [
        {"url": "https://www.philips-hue.com/de-de/support", "label": "Philips Hue Support"},
    ],
    "sonos": [
        {"url": "https://support.sonos.com/de-de", "label": "Sonos Support"},
    ],
}


def _normalize_mac(mac: str | None) -> str:
    if not mac:
        return ""
    sanitized = mac.strip().upper().replace("-", ":")
    return ":".join(part.zfill(2) for part in sanitized.split(":") if part)


def identify_device(mac: str | None) -> dict[str, str]:
    normalized = _normalize_mac(mac)
    prefix = normalized[:8]
    vendor, device_type_guess, suggested_category = OUI_MAP.get(
        prefix,
        ("Unbekannt", "Unbekanntes Gerät", "Sonstige"),
    )
    return {
        "vendor": vendor,
        "device_type_guess": device_type_guess,
        "suggested_category": suggested_category,
    }


def suggest_sources(vendor: str) -> list[dict[str, str]]:
    if not vendor:
        return [{"url": "https://www.google.com", "label": "Web-Suche"}]
    sources = VENDOR_SOURCES.get(vendor.lower())
    if sources:
        return sources
    query = vendor.strip().replace(" ", "+")
    return [{"url": f"https://www.google.com/search?q={query}+manual", "label": "Web-Suche"}]


async def scan_via_fritzbox() -> list[dict]:
    started = time.monotonic()
    try:
        devices = await run_in_threadpool(get_devices_filtered, 256, False)
    except Exception as exc:
        security_log.warning("magic_links_scan_failed", error=str(exc))
        return []

    hosts: list[dict] = []
    for device in devices:
        if time.monotonic() - started > 120:
            security_log.warning("magic_links_scan_timeout", collected=len(hosts))
            break

        hosts.append(
            {
                "name": getattr(device, "name", "Unknown") or "Unknown",
                "ip": getattr(device, "ip", "0.0.0.0") or "0.0.0.0",
                "mac_address": getattr(device, "mac", None),
                "interface_type": getattr(device, "interface", None),
                "is_active": bool(getattr(device, "active", True)),
                "address_source": "fritzbox-tr064",
            }
        )
        await asyncio.sleep(0.1)

    return hosts


async def scan_via_network_config() -> list[dict]:
    try:
        hosts = await run_in_threadpool(run_network_scan)
    except Exception as exc:
        security_log.warning("magic_links_network_scan_failed", error=str(exc))
        return []

    rows: list[dict] = []
    for host in hosts:
        ip = str(getattr(host, "ip", "") or "").strip()
        if not ip:
            continue
        hostname = str(getattr(host, "hostname", "") or "").strip()
        rows.append(
            {
                "name": hostname or ip,
                "ip": ip,
                "mac_address": None,
                "interface_type": None,
                "is_active": True,
                "address_source": "network-scan",
            }
        )
    return rows


def _merge_hosts(*sources: list[dict]) -> list[dict]:
    merged: list[dict] = []
    by_mac: dict[str, int] = {}
    by_ip: dict[str, int] = {}

    for source in sources:
        for host in source:
            mac = _normalize_mac(str(host.get("mac_address") or "")) or ""
            ip = str(host.get("ip") or "").strip()

            existing_idx: int | None = None
            if mac and mac in by_mac:
                existing_idx = by_mac[mac]
            elif ip and ip in by_ip:
                existing_idx = by_ip[ip]

            if existing_idx is None:
                item = dict(host)
                merged.append(item)
                idx = len(merged) - 1
                if mac:
                    by_mac[mac] = idx
                if ip:
                    by_ip[ip] = idx
                continue

            current = merged[existing_idx]
            for key, value in host.items():
                if value in (None, ""):
                    continue
                current[key] = value

            merged_mac = _normalize_mac(str(current.get("mac_address") or "")) or ""
            merged_ip = str(current.get("ip") or "").strip()
            if merged_mac:
                by_mac[merged_mac] = existing_idx
            if merged_ip:
                by_ip[merged_ip] = existing_idx

    return merged


async def scan_and_identify(db: AsyncSession) -> dict:
    started = time.monotonic()
    network_hosts, fritz_hosts = await asyncio.gather(
        scan_via_network_config(),
        scan_via_fritzbox(),
    )
    hosts = _merge_hosts(network_hosts, fritz_hosts)
    created = 0
    updated = 0
    new_devices: list[dict] = []
    now = datetime.utcnow()

    for host in hosts:
        mac = _normalize_mac(host.get("mac_address")) or None
        ip = str(host.get("ip") or "0.0.0.0")
        info = identify_device(mac)
        sources = suggest_sources(info["vendor"])

        existing: NetworkDevice | None = None
        if mac:
            existing = (
                await db.execute(select(NetworkDevice).where(NetworkDevice.mac_address == mac))
            ).scalar_one_or_none()
        if existing is None:
            existing = (
                await db.execute(select(NetworkDevice).where(NetworkDevice.ip == ip))
            ).scalar_one_or_none()

        if existing is None:
            device = NetworkDevice(
                name=str(host.get("name") or ip),
                ip=ip,
                mac_address=mac,
                hostname=str(host.get("name") or "")[:200] or None,
                category_name=info["suggested_category"],
                vendor=info["vendor"],
                device_type_guess=info["device_type_guess"],
                interface_type=str(host.get("interface_type") or "")[:20] or None,
                last_seen=now,
                is_active=bool(host.get("is_active", True)),
            )
            db.add(device)
            created += 1
            new_devices.append(
                {
                    "name": str(host.get("name") or ip),
                    "ip": ip,
                    "mac_address": mac,
                    "vendor": info["vendor"],
                    "suggested_category": info["suggested_category"],
                    "suggested_sources": sources,
                }
            )
            continue

        existing.name = str(host.get("name") or existing.name)
        existing.ip = ip
        if mac:
            existing.mac_address = mac
        existing.hostname = str(host.get("name") or "")[:200] or existing.hostname
        # Keep manually maintained values if scan can only classify as "unknown".
        if info["vendor"] != "Unbekannt" or not existing.vendor:
            existing.vendor = info["vendor"]
        if info["device_type_guess"] != "Unbekanntes Gerät" or not existing.device_type_guess:
            existing.device_type_guess = info["device_type_guess"]
        existing.category_name = info["suggested_category"]
        existing.interface_type = str(host.get("interface_type") or "")[:20] or existing.interface_type
        existing.last_seen = now
        existing.is_active = bool(host.get("is_active", True))
        updated += 1

    await db.commit()
    duration_seconds = round(time.monotonic() - started, 2)
    return {
        "found": len(hosts),
        "new": created,
        "updated": updated,
        "duration_seconds": duration_seconds,
        "new_devices": new_devices,
    }
