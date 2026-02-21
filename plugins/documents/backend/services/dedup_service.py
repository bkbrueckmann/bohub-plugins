from __future__ import annotations

from app.models.document import DocumentRecord
from app.services.duplicate_detector import find_duplicates


def detect_duplicates(target: DocumentRecord, pool: list[DocumentRecord], fuzzy_threshold: float = 0.94) -> list[str]:
    return find_duplicates(target=target, pool=pool, fuzzy_threshold=fuzzy_threshold)
