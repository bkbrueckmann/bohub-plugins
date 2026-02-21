from pathlib import Path
from typing import Optional

import paramiko


def _load_key(key_path: Path) -> paramiko.PKey:
    try:
        return paramiko.Ed25519Key.from_private_key_file(str(key_path))
    except paramiko.SSHException:
        return paramiko.RSAKey.from_private_key_file(str(key_path))


def create_client(host: str, username: str, port: int, key_path: Path) -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        hostname=host,
        port=port,
        username=username,
        pkey=_load_key(key_path),
        timeout=8.0,
        auth_timeout=8.0,
        banner_timeout=8.0,
    )
    return client
