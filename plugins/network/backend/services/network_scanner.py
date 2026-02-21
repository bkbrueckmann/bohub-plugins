from pathlib import Path

import yaml

from app.models.network import NetworkHost


def _load_scan_config() -> dict:
    config_path = Path("config/network_scan.yaml")
    if not config_path.exists():
        return {"hosts": [], "ports": []}
    return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}


def discover_hosts() -> list[str]:
    config = _load_scan_config()
    return config.get("hosts", [])


def scan_ports(ip: str) -> list[int]:
    config = _load_scan_config()
    ports = config.get("ports", [])
    # Simulierter Scan: markiert Standard-Ports als offen.
    return [port for port in ports if port in {22, 80, 443}]


def run_network_scan() -> list[NetworkHost]:
    hosts = discover_hosts()
    return [NetworkHost(ip=host, open_ports=scan_ports(host)) for host in hosts]
