from __future__ import annotations

from app.models.document import DocumentRecord


def determine_status(document: DocumentRecord) -> str:
    if document.duplicates:
        return "duplicate"
    if document.finance.extracted and document.finance.amount_eur is not None:
        return "ready_for_booking"
    if len(document.ocr_text.strip()) < 20:
        return "needs_review"
    return "processed"


def update_workflow(document: DocumentRecord) -> DocumentRecord:
    return document.model_copy(update={"workflow_status": determine_status(document)})

