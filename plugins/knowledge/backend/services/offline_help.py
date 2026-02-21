"""Offline help service with local docs indexing and search."""
from __future__ import annotations

import re
from pathlib import Path

from app.models.update import OfflineHelpEntry, OfflineHelpSearchResult

DOCS_PATH = Path("docs")

_DEFAULT_HELP: list[OfflineHelpEntry] = [
    OfflineHelpEntry(
        id="update-check",
        title="Check for updates",
        content="Use GET /api/updates/check to compare your current version with the configured channel.",
        tags=["updates", "api", "check"],
    ),
    OfflineHelpEntry(
        id="update-install",
        title="Install an update",
        content="Use POST /api/updates/install with dry_run=true first, then run the real install.",
        tags=["updates", "install", "safety"],
    ),
    OfflineHelpEntry(
        id="update-rollback",
        title="Rollback an update",
        content="Use POST /api/updates/rollback. Configure scripts.rollback_script for real rollback runs.",
        tags=["updates", "rollback", "recovery"],
    ),
]


def _read_markdown_entries(limit: int = 25) -> list[OfflineHelpEntry]:
    """Read selected markdown docs and expose them as help entries."""
    if not DOCS_PATH.exists():
        return []

    entries: list[OfflineHelpEntry] = []
    for file in sorted(DOCS_PATH.glob("*.md"))[:limit]:
        text = file.read_text(encoding="utf-8", errors="replace").strip()
        if not text:
            continue

        first_heading = ""
        for line in text.splitlines():
            if line.startswith("#"):
                first_heading = line.lstrip("#").strip()
                break
        title = first_heading or file.stem.replace("-", " ").title()
        content = re.sub(r"\s+", " ", text)[:1000]
        tags = [file.stem.lower(), "docs", "offline-help"]
        entries.append(
            OfflineHelpEntry(
                id=f"doc-{file.stem.lower()}",
                title=title,
                content=content,
                tags=tags,
            )
        )
    return entries


def get_offline_help_entries() -> list[OfflineHelpEntry]:
    """Return built-in plus indexed markdown help entries."""
    return [*_DEFAULT_HELP, *_read_markdown_entries()]


def search_offline_help(query: str, limit: int = 10) -> OfflineHelpSearchResult:
    """Search offline help entries by query terms."""
    terms = [part for part in query.lower().split() if part]
    all_entries = get_offline_help_entries()
    if not terms:
        matches = all_entries[:limit]
        return OfflineHelpSearchResult(query=query, total=len(matches), entries=matches)

    scored: list[tuple[int, OfflineHelpEntry]] = []
    for entry in all_entries:
        haystack = " ".join([entry.title, entry.content, " ".join(entry.tags)]).lower()
        score = sum(1 for term in terms if term in haystack)
        if score:
            scored.append((score, entry))

    scored.sort(key=lambda item: item[0], reverse=True)
    matches = [entry for _, entry in scored[:limit]]
    return OfflineHelpSearchResult(query=query, total=len(matches), entries=matches)
