from __future__ import annotations

from app.models.fritzbox import FritzSmartHomeDevice
from app.core.settings import read_secret_file
from app.services.fritzbox_aha import FritzAhaConfig, fetch_smarthome_devices
from app.services.settings_service import get_settings

_SMART_HOME: list[FritzSmartHomeDevice] = [
    FritzSmartHomeDevice(
        ain="087610123456",
        name="Steckdose Wohnzimmer",
        product_name="FRITZ!DECT 200",
        present=True,
        power_w=42.3,
        energy_wh=12840.0,
    ),
    FritzSmartHomeDevice(
        ain="099950654321",
        name="Heizung Buero",
        product_name="FRITZ!DECT 302",
        present=True,
        temperature_c=21.7,
    ),
]


def _fritz_settings() -> dict:
    try:
        return get_settings("fritzbox")
    except ValueError:
        return {}


def _integration_mode() -> str:
    cfg = _fritz_settings()
    return str(cfg.get("integration") or "mock").strip().lower()


def list_smarthome_devices() -> list[FritzSmartHomeDevice]:
    return sorted(_SMART_HOME, key=lambda item: item.name.lower())


def refresh_smarthome_devices() -> list[FritzSmartHomeDevice]:
    """
    Pulls the current SmartHome device list from the FRITZ!Box (AHA).
    """
    global _SMART_HOME
    if _integration_mode() == "mock":
        return list_smarthome_devices()

    cfg = _fritz_settings()
    base_url = str(cfg.get("url") or "http://192.168.178.1").strip()
    username = str(cfg.get("username") or "").strip()
    secret_ref = str(cfg.get("password_secret") or "").strip()
    password = str(read_secret_file(secret_ref) or "").strip() if secret_ref else ""
    if not base_url or not username or not password:
        raise RuntimeError("FritzBox SmartHome refresh requires url + username + password_secret")

    devices = fetch_smarthome_devices(FritzAhaConfig(base_url=base_url, username=username, password=password))
    _SMART_HOME = devices
    return list_smarthome_devices()


def reset_smarthome_state() -> None:
    _SMART_HOME.clear()
