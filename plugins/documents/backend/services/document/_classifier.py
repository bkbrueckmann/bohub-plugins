from __future__ import annotations

from app.services.doc_auto_naming import analyze_ocr_text


def classify(text: str) -> dict[str, str]:
    return analyze_ocr_text(text)
