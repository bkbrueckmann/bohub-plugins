from __future__ import annotations

import re
from datetime import datetime
from threading import Lock

_RE_NON_WORD = re.compile(r"[^a-z0-9]+")
_LOCK = Lock()


def analyze_ocr_text(text: str) -> dict[str, str]:
    lowered = text.lower()
    doc_type = "dokument"
    if any(token in lowered for token in ["rechnung", "invoice", "betrag", "summe"]):
        doc_type = "rechnung"
    elif any(token in lowered for token in ["vertrag", "contract"]):
        doc_type = "vertrag"
    elif any(token in lowered for token in ["bescheid", "steuer", "amt"]):
        doc_type = "bescheid"
    sender = "unbekannt"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines:
        sender = lines[0][:42]
    return {"type": doc_type, "sender_hint": sender}


def generate_filename(document_id: str, text: str, created_at: datetime) -> str:
    analysis = analyze_ocr_text(text)
    sender = analysis["sender_hint"].lower()
    sender_slug = _RE_NON_WORD.sub("-", sender).strip("-")
    if not sender_slug:
        sender_slug = "unbekannt"
    return f"{created_at.date().isoformat()}_{analysis['type']}_{sender_slug}_{document_id}.txt"


def rename_with_locking(document_id: str, text: str, created_at: datetime) -> str:
    with _LOCK:
        return generate_filename(document_id=document_id, text=text, created_at=created_at)

