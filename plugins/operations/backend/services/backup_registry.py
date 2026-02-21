from __future__ import annotations

from app.services.backup_auditor import audit_backups


def list_registered_backups(backup_dir: str = "app/backups") -> list[dict]:
    jobs = audit_backups(backup_dir=backup_dir)
    return [job.model_dump() for job in jobs]
