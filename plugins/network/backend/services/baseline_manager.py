from app.models.network import NetworkHost, NetworkPortBaseline

_BASELINES: dict[str, NetworkPortBaseline] = {}


def set_baseline(hosts: list[NetworkHost]) -> list[NetworkPortBaseline]:
    baselines: list[NetworkPortBaseline] = []
    for host in hosts:
        baseline = NetworkPortBaseline(ip=host.ip, allowed_ports=host.open_ports)
        _BASELINES[host.ip] = baseline
        baselines.append(baseline)
    return baselines


def detect_drift(hosts: list[NetworkHost]) -> list[dict]:
    drifts: list[dict] = []
    for host in hosts:
        baseline = _BASELINES.get(host.ip)
        if not baseline:
            drifts.append({"ip": host.ip, "status": "new_host", "unexpected_ports": host.open_ports})
            continue
        unexpected = sorted(set(host.open_ports) - set(baseline.allowed_ports))
        if unexpected:
            drifts.append({"ip": host.ip, "status": "port_drift", "unexpected_ports": unexpected})
    return drifts


def reset_baseline() -> None:
    _BASELINES.clear()
