from pathlib import Path

from cryptography.fernet import Fernet

from app.core.settings import settings


def _load_key(path: Path) -> bytes:
    if not path.exists():
        raise FileNotFoundError(f"Backup key not found at {path}")
    return path.read_bytes().strip()


def encrypt_backup(source_path: Path, destination_path: Path) -> None:
    key = _load_key(Path(settings.backup_key_path))
    fernet = Fernet(key)
    destination_path.write_bytes(fernet.encrypt(source_path.read_bytes()))


def backup_key_status() -> dict:
    key_path = Path(settings.backup_key_path)
    if not key_path.exists():
        return {
            "configured_path": str(key_path),
            "exists": False,
            "valid_fernet_key": False,
            "error": "key_not_found",
        }
    try:
        key = _load_key(key_path)
        Fernet(key)
        return {
            "configured_path": str(key_path),
            "exists": True,
            "valid_fernet_key": True,
        }
    except Exception as exc:  # pylint: disable=broad-except
        return {
            "configured_path": str(key_path),
            "exists": True,
            "valid_fernet_key": False,
            "error": str(exc),
        }
