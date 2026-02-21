from __future__ import annotations

import re


def summarize_document(text: str, max_words: int = 28) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return "Kein Inhalt erkannt."
    words = cleaned.split(" ")
    if len(words) <= max_words:
        return cleaned
    return " ".join(words[:max_words]) + " ..."

