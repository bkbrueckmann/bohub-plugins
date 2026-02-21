from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urljoin

import httpx

from app.models.fritzbox import FritzSmartHomeDevice


@dataclass(frozen=True)
class FritzAhaConfig:
    base_url: str
    username: str
    password: str


def _md5_utf16le(value: str) -> str:
    return hashlib.md5(value.encode("utf-16le")).hexdigest()


def _parse_sid(xml_text: str) -> tuple[str, str]:
    root = ET.fromstring(xml_text)
    sid = (root.findtext("SID") or "").strip()
    challenge = (root.findtext("Challenge") or "").strip()
    return sid, challenge


def login_sid(config: FritzAhaConfig, timeout_s: float = 8.0) -> str:
    """
    FritzOS login via challenge-response.
    Uses /login_sid.lua?version=2.
    """
    url = urljoin(config.base_url.rstrip("/") + "/", "login_sid.lua")
    with httpx.Client(timeout=timeout_s, follow_redirects=True) as client:
        first = client.get(url, params={"version": "2"})
        first.raise_for_status()
        sid, challenge = _parse_sid(first.text)
        if sid and sid != "0000000000000000":
            return sid
        if not challenge:
            raise RuntimeError("Missing FritzOS challenge")
        response = f"{challenge}-{_md5_utf16le(f'{challenge}-{config.password}')}"
        second = client.get(url, params={"version": "2", "username": config.username, "response": response})
        second.raise_for_status()
        sid2, _ = _parse_sid(second.text)
        if not sid2 or sid2 == "0000000000000000":
            raise RuntimeError("FritzOS login failed (SID invalid)")
        return sid2


def fetch_devicelistinfos(config: FritzAhaConfig, sid: str, timeout_s: float = 10.0) -> str:
    url = urljoin(config.base_url.rstrip("/") + "/", "webservices/homeautoswitch.lua")
    with httpx.Client(timeout=timeout_s, follow_redirects=True) as client:
        resp = client.get(url, params={"sid": sid, "switchcmd": "getdevicelistinfos"})
        resp.raise_for_status()
        return resp.text


def _as_bool(value: str | None) -> bool:
    return str(value or "").strip() in {"1", "true", "True", "yes", "on"}


def _text(elem: ET.Element | None, path: str) -> str | None:
    if elem is None:
        return None
    found = elem.find(path)
    if found is None or found.text is None:
        return None
    text = found.text.strip()
    return text if text else None


def _first_text(elem: ET.Element, paths: Iterable[str]) -> str | None:
    for path in paths:
        value = _text(elem, path)
        if value is not None:
            return value
    return None


def parse_devicelistinfos(xml_text: str) -> list[FritzSmartHomeDevice]:
    root = ET.fromstring(xml_text)
    devices: list[FritzSmartHomeDevice] = []
    for dev in root.findall(".//device"):
        ain = dev.attrib.get("identifier") or dev.attrib.get("ain") or dev.attrib.get("id") or "unknown"
        name = _text(dev, "name") or ain
        product_name = (
            _first_text(dev, ["productname", "deviceinfo/productname", "deviceinfo/name"]) or "FRITZ!SmartHome"
        )
        present = _as_bool(dev.attrib.get("present")) or _as_bool(_text(dev, "present"))

        # Temperature: celsius is in 0.1°C units.
        temperature_c: float | None = None
        celsius_10 = _first_text(dev, ["temperature/celsius", "hkr/tist"])
        if celsius_10 is not None:
            try:
                temperature_c = round(int(celsius_10) / 10.0, 1)
            except ValueError:
                temperature_c = None

        # Power meter: power is mW, energy is Wh.
        power_w: float | None = None
        energy_wh: float | None = None
        power_mw = _text(dev, "powermeter/power")
        if power_mw is not None:
            try:
                power_w = round(int(power_mw) / 1000.0, 2)
            except ValueError:
                power_w = None
        energy = _text(dev, "powermeter/energy")
        if energy is not None:
            try:
                energy_wh = float(int(energy))
            except ValueError:
                energy_wh = None

        devices.append(
            FritzSmartHomeDevice(
                ain=str(ain).strip(),
                name=name,
                product_name=product_name,
                present=present,
                temperature_c=temperature_c,
                power_w=power_w,
                energy_wh=energy_wh,
            )
        )
    return sorted(devices, key=lambda item: item.name.lower())


def fetch_smarthome_devices(config: FritzAhaConfig) -> list[FritzSmartHomeDevice]:
    sid = login_sid(config)
    xml_text = fetch_devicelistinfos(config, sid=sid)
    return parse_devicelistinfos(xml_text)

