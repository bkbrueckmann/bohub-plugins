from __future__ import annotations

from app.models.document import DocumentIngestRequest
from app.services.document_intelligence import ingest_document


def process(document_id: str, ocr_text: str, source: str = "ocr") -> dict:
    payload = DocumentIngestRequest(document_id=document_id, source=source, ocr_text=ocr_text)
    record = ingest_document(payload)
    return record.model_dump()
