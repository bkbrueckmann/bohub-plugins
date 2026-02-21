from __future__ import annotations

from app.services.expiry_tracker import process_ocr_document
from app.services.privacy_scanner import post_ocr_privacy_hook


def run(document_id: str, text: str) -> dict:
    expiry = process_ocr_document(document_id=document_id, text=text)
    privacy = post_ocr_privacy_hook(document_id=document_id, text=text)
    return {
        "document_id": document_id,
        "expiry": [item.model_dump() for item in expiry],
        "privacy": privacy.model_dump(),
    }
