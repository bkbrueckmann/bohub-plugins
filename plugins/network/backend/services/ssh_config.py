from pathlib import Path
from typing import Any, Dict

import yaml

CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "ssh.yaml"


def load_ssh_config() -> Dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {"allowed_hosts": [], "allowed_commands": []}
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
