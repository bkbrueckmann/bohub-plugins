from __future__ import annotations

import re
from difflib import SequenceMatcher
from hashlib import sha256

from app.models.document import DocumentRecord


def normalized_hash(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.lower()).strip()
    return sha256(normalized.encode("utf-8")).hexdigest()


def find_duplicates(target: DocumentRecord, pool: list[DocumentRecord], fuzzy_threshold: float = 0.94) -> list[str]:
    duplicates: list[str] = []
    target_norm = re.sub(r"\s+", " ", target.ocr_text.lower()).strip()
    for candidate in pool:
        if candidate.document_id == target.document_id:
            continue
        if candidate.content_hash == target.content_hash:
            duplicates.append(candidate.document_id)
            continue
        cand_norm = re.sub(r"\s+", " ", candidate.ocr_text.lower()).strip()
        ratio = SequenceMatcher(a=target_norm, b=cand_norm).ratio()
        if ratio >= fuzzy_threshold:
            duplicates.append(candidate.document_id)
    return sorted(set(duplicates))

