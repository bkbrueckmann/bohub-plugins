from pathlib import Path

from app.models.backup import BackupJob


def audit_backups(backup_dir: str = "app/backups") -> list[BackupJob]:
    path = Path(backup_dir)
    if not path.exists():
        return [BackupJob(backup_name="default", healthy=False, detail="Backup directory missing")]

    jobs: list[BackupJob] = []
    for file in path.glob("*"):
        jobs.append(
            BackupJob(
                backup_name=file.name,
                healthy=file.stat().st_size > 0,
                detail="ok" if file.stat().st_size > 0 else "empty backup",
            )
        )
    if not jobs:
        jobs.append(BackupJob(backup_name="none", healthy=False, detail="No backups found"))
    return jobs


def run_weekly_audit() -> list[BackupJob]:
    return audit_backups()
