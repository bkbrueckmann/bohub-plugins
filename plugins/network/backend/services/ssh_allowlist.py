from fnmatch import fnmatch
from typing import Iterable


def is_command_allowed(command: str, allowlist: Iterable[str]) -> bool:
    return any(fnmatch(command, pattern) for pattern in allowlist)
