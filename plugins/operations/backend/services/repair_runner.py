from datetime import datetime, timedelta
from pathlib import Path

import yaml

from app.models.repair import RepairJob, RepairStatus

_ATTEMPTS_PER_SERVICE: dict[str, int] = {}
_RECENT_EXECUTIONS: list[datetime] = []


def _load_config() -> dict:
    config_path = Path("config/repair.yaml")
    if not config_path.exists():
        return {
            "max_attempts_per_service": 3,
            "max_total_attempts_per_hour": 10,
        }
    return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}


def run_repair(job: RepairJob) -> RepairJob:
    config = _load_config()
    max_service_attempts = int(config.get("max_attempts_per_service", 3))
    max_total_attempts = int(config.get("max_total_attempts_per_hour", 10))

    now = datetime.utcnow()
    one_hour_ago = now - timedelta(hours=1)
    _RECENT_EXECUTIONS[:] = [timestamp for timestamp in _RECENT_EXECUTIONS if timestamp >= one_hour_ago]

    current_attempts = _ATTEMPTS_PER_SERVICE.get(job.service_name, 0)
    if current_attempts >= max_service_attempts or len(_RECENT_EXECUTIONS) >= max_total_attempts:
        job.status = RepairStatus.BLOCKED
        job.message = "Safety limits erreicht"
        return job

    _ATTEMPTS_PER_SERVICE[job.service_name] = current_attempts + 1
    _RECENT_EXECUTIONS.append(now)

    job.status = RepairStatus.EXECUTED
    job.attempts = _ATTEMPTS_PER_SERVICE[job.service_name]
    job.message = "Repair ausgefuehrt"
    return job


def run_scheduled_repair_cycle(service_states: list[dict]) -> list[RepairJob]:
    from app.services.crashloop_detector import detect_crashloops

    return [run_repair(job) for job in detect_crashloops(service_states)]


def reset_repair_state() -> None:
    _ATTEMPTS_PER_SERVICE.clear()
    _RECENT_EXECUTIONS.clear()
