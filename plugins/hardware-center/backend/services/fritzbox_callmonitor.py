from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from uuid import uuid4

from app.models.fritzbox import FritzCallEntry, FritzPhonebookEntry

_CALLS: list[FritzCallEntry] = []
_PHONEBOOK: list[FritzPhonebookEntry] = []


def _hash_number(number: str) -> str:
    normalized = "".join(ch for ch in number if ch.isdigit() or ch == "+")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _mask_number(number: str) -> str:
    normalized = "".join(ch for ch in number if ch.isdigit() or ch == "+")
    if len(normalized) <= 4:
        return "***"
    return f"{normalized[:3]}***{normalized[-2:]}"


def ingest_call(call_type: str, caller: str, called: str, duration_seconds: int, timestamp: datetime | None = None) -> FritzCallEntry:
    call = FritzCallEntry(
        id=f"call-{uuid4().hex[:10]}",
        call_type=call_type,
        caller=caller,
        called=called,
        caller_masked=_mask_number(caller),
        called_masked=_mask_number(called),
        caller_hash=_hash_number(caller),
        called_hash=_hash_number(called),
        timestamp=timestamp or datetime.utcnow(),
        duration_seconds=max(0, duration_seconds),
    )
    _CALLS.append(call)
    return call


def list_calls(limit: int = 100, reveal_numbers: bool = False) -> list[FritzCallEntry]:
    items = sorted(_CALLS, key=lambda item: item.timestamp, reverse=True)[: max(1, min(limit, 1000))]
    if reveal_numbers:
        return items
    # Default: only masked numbers leave the service.
    return [
        item.model_copy(update={"caller": None, "called": None})
        for item in items
    ]


def prune_calls(retention_days: int) -> int:
    cutoff = datetime.utcnow() - timedelta(days=max(1, retention_days))
    before = len(_CALLS)
    _CALLS[:] = [item for item in _CALLS if item.timestamp >= cutoff]
    return before - len(_CALLS)


def sync_phonebook(entries: list[dict[str, str]]) -> list[FritzPhonebookEntry]:
    _PHONEBOOK.clear()
    now = datetime.utcnow()
    for item in entries:
        number = str(item.get("number", ""))
        _PHONEBOOK.append(
            FritzPhonebookEntry(
                name=str(item.get("name", "Unbekannt")),
                number_masked=_mask_number(number),
                number_hash=_hash_number(number),
                last_synced_at=now,
            )
        )
    return list(_PHONEBOOK)


def list_phonebook() -> list[FritzPhonebookEntry]:
    return sorted(_PHONEBOOK, key=lambda item: item.name.lower())


def lookup_phonebook(number: str) -> FritzPhonebookEntry | None:
    needle = _hash_number(number)
    for item in _PHONEBOOK:
        if item.number_hash == needle:
            return item
    return None


def recent_calls_for_stream(limit: int = 10) -> list[FritzCallEntry]:
    return list_calls(limit=limit)


def reset_callmonitor_state() -> None:
    _CALLS.clear()
    _PHONEBOOK.clear()
