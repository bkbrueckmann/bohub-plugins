from pathlib import Path
from typing import Tuple

from app.core.settings import settings
from app.core.validators import validate_command
from plugins.network.backend.services.ssh_allowlist import is_command_allowed
from plugins.network.backend.services.ssh_client import create_client
from plugins.network.backend.services.ssh_config import load_ssh_config


def execute_command(host: str, username: str, port: int, command: str, dry_run: bool) -> Tuple[str, str]:
    config = load_ssh_config()
    allow_hosts = config.get("allowed_hosts", [])
    allow_commands = config.get("allowed_commands", [])

    if host not in allow_hosts:
        raise ValueError("Host not allowlisted")

    command = validate_command(command)
    if not is_command_allowed(command, allow_commands):
        raise ValueError("Command not allowlisted")

    if dry_run:
        return "dry_run", ""

    key_path = Path(settings.backup_key_path).parent / "bohub_ssh_key"
    client = create_client(host, username, port, key_path)
    try:
        try:
            stdin, stdout, stderr = client.exec_command(command, timeout=8.0)
        except TypeError:
            # Keep compatibility with lightweight test/mocked clients.
            stdin, stdout, stderr = client.exec_command(command)
        if hasattr(stdout, "channel") and hasattr(stdout.channel, "settimeout"):
            stdout.channel.settimeout(8.0)
        if hasattr(stderr, "channel") and hasattr(stderr.channel, "settimeout"):
            stderr.channel.settimeout(8.0)
        return stdout.read().decode(), stderr.read().decode()
    finally:
        client.close()
