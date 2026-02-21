from __future__ import annotations

from app.models.document import DocumentRecord


def link_documents(target: DocumentRecord, pool: list[DocumentRecord]) -> list[str]:
    linked: list[str] = []
    for candidate in pool:
        if candidate.document_id == target.document_id:
            continue
        shared_sender = target.finance.sender and target.finance.sender == candidate.finance.sender
        shared_iban = target.finance.iban and target.finance.iban == candidate.finance.iban
        shared_category = target.category == candidate.category
        if shared_sender or shared_iban or shared_category:
            linked.append(candidate.document_id)
    return sorted(set(linked))

