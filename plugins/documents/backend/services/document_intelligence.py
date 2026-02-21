from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from app.models.document import (
    DocumentIngestRequest,
    DocumentInsights,
    DocumentIntegrationSnapshot,
    DocumentRecord,
    DocumentSearchRequest,
)
from app.services.doc_auto_naming import rename_with_locking
from app.services.doc_linker import link_documents
from app.services.doc_summary import summarize_document
from app.services.duplicate_detector import find_duplicates, normalized_hash
from app.services.finance_extractor import extract_financial_data
from app.services.workflow_engine import update_workflow

_DOCS: dict[str, DocumentRecord] = {}


def ingest_document(payload: DocumentIngestRequest) -> DocumentRecord:
    document_id = payload.document_id or f"doc-{uuid4().hex[:10]}"
    filename = rename_with_locking(document_id=document_id, text=payload.ocr_text, created_at=payload.created_at)
    base = DocumentRecord(
        document_id=document_id,
        filename=filename,
        source=payload.source,
        category=payload.category,
        ocr_text=payload.ocr_text,
        summary=summarize_document(payload.ocr_text),
        content_hash=normalized_hash(payload.ocr_text),
        finance=extract_financial_data(payload.ocr_text),
        updated_at=datetime.utcnow(),
        created_at=payload.created_at,
    )

    pool = list(_DOCS.values())
    duplicates = find_duplicates(base, pool)
    links = link_documents(base, pool)
    with_relations = base.model_copy(update={"duplicates": duplicates, "links": links})
    with_workflow = update_workflow(with_relations)
    _DOCS[document_id] = with_workflow

    # Refresh links of existing docs to include the new one.
    for existing in list(_DOCS.values()):
        if existing.document_id == document_id:
            continue
        new_links = link_documents(existing, list(_DOCS.values()))
        _DOCS[existing.document_id] = existing.model_copy(update={"links": new_links, "updated_at": datetime.utcnow()})

    return _DOCS[document_id]


def get_document(document_id: str) -> DocumentRecord | None:
    return _DOCS.get(document_id)


def list_documents() -> list[DocumentRecord]:
    return sorted(_DOCS.values(), key=lambda item: item.created_at, reverse=True)


def document_timeline(limit: int = 100) -> list[dict]:
    docs = list_documents()[:limit]
    timeline: list[dict] = []
    for item in docs:
        timeline.append(
            {
                "timestamp": item.created_at.isoformat(),
                "document_id": item.document_id,
                "filename": item.filename,
                "status": item.workflow_status,
                "category": item.category,
                "sender": item.finance.sender,
                "amount_eur": item.finance.amount_eur,
            }
        )
    return timeline


def search_documents(filters: DocumentSearchRequest) -> list[DocumentRecord]:
    results = list_documents()
    if filters.query:
        query = filters.query.lower()
        results = [item for item in results if query in item.ocr_text.lower() or query in item.filename.lower()]
    if filters.status:
        results = [item for item in results if item.workflow_status == filters.status]
    if filters.sender:
        sender = filters.sender.upper()
        results = [item for item in results if (item.finance.sender or "").upper() == sender]
    if filters.category:
        results = [item for item in results if item.category.lower() == filters.category.lower()]
    if filters.min_amount is not None:
        results = [item for item in results if (item.finance.amount_eur or 0.0) >= filters.min_amount]
    if filters.max_amount is not None:
        results = [item for item in results if (item.finance.amount_eur or 0.0) <= filters.max_amount]
    if filters.has_iban is True:
        results = [item for item in results if item.finance.iban is not None]
    if filters.has_iban is False:
        results = [item for item in results if item.finance.iban is None]
    return results


def document_insights() -> DocumentInsights:
    docs = list_documents()
    status_breakdown: dict[str, int] = {}
    sender_breakdown: dict[str, int] = {}
    duplicates = 0
    linked = 0
    amounts: list[float] = []

    for item in docs:
        status_breakdown[item.workflow_status] = status_breakdown.get(item.workflow_status, 0) + 1
        sender = item.finance.sender or "UNBEKANNT"
        sender_breakdown[sender] = sender_breakdown.get(sender, 0) + 1
        duplicates += len(item.duplicates)
        linked += len(item.links)
        if item.finance.amount_eur is not None:
            amounts.append(item.finance.amount_eur)

    average = sum(amounts) / len(amounts) if amounts else 0.0
    return DocumentInsights(
        total_documents=len(docs),
        status_breakdown=status_breakdown,
        sender_breakdown=sender_breakdown,
        duplicates_count=duplicates,
        linked_documents=linked,
        average_amount_eur=round(average, 2),
    )


def integration_snapshot() -> DocumentIntegrationSnapshot:
    docs = list_documents()
    return DocumentIntegrationSnapshot(
        timeline=document_timeline(limit=50),
        insights=document_insights(),
        recent_documents=docs[:10],
    )


def reset_document_state() -> None:
    _DOCS.clear()

