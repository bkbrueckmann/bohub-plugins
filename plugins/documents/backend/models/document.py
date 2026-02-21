from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DocumentIngestRequest(BaseModel):
    document_id: str | None = None
    ocr_text: str
    source: str = "ocr"
    category: str = "Inbox"
    created_at: datetime = Field(default_factory=datetime.utcnow)


class FinanceData(BaseModel):
    sender: str | None = None
    amount_eur: float | None = None
    iban: str | None = None
    iban_masked: str | None = None
    extracted: bool = False


class DocumentRecord(BaseModel):
    document_id: str
    filename: str
    source: str = "ocr"
    category: str = "Inbox"
    ocr_text: str
    summary: str = ""
    workflow_status: str = "new"
    content_hash: str
    finance: FinanceData = Field(default_factory=FinanceData)
    duplicates: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class DocumentSearchRequest(BaseModel):
    query: str | None = None
    status: str | None = None
    sender: str | None = None
    min_amount: float | None = None
    max_amount: float | None = None
    has_iban: bool | None = None
    category: str | None = None


class DocumentInsights(BaseModel):
    total_documents: int
    status_breakdown: dict[str, int]
    sender_breakdown: dict[str, int]
    duplicates_count: int
    linked_documents: int
    average_amount_eur: float


class DocumentIntegrationSnapshot(BaseModel):
    generated_at: datetime = Field(default_factory=datetime.utcnow)
    timeline: list[dict[str, Any]]
    insights: DocumentInsights
    recent_documents: list[DocumentRecord]

