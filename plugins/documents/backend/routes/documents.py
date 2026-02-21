from fastapi import APIRouter, Body, HTTPException, Request

from app.core.limiting import limiter, rate_limits
from app.core.security import decode_token
from app.core.settings import settings
from app.models.auth import Role
from app.models.document import DocumentIngestRequest, DocumentSearchRequest
from app.services.document_intelligence import (
    document_insights,
    document_timeline,
    get_document,
    ingest_document,
    integration_snapshot,
    list_documents,
    search_documents,
)

router = APIRouter(prefix="/api/documents", tags=["documents"])

_ROLE_RANK = {
    Role.readonly: 1,
    Role.user: 2,
    Role.admin: 3,
    Role.service: 4,
}


def _authorize(request: Request, required_role: Role) -> None:
    if settings.environment.lower() == "dev" or settings.auth_disabled:
        return
    auth = request.headers.get("authorization", "")
    token = ""
    if auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1].strip()
    else:
        token = str(request.cookies.get("bohub_access_token", "")).strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = decode_token(token)
    if _ROLE_RANK[user.role] < _ROLE_RANK[required_role]:
        raise HTTPException(status_code=403, detail="Insufficient role")


@router.post("/ingest")
@limiter.limit(rate_limits.write_endpoints)
async def ingest(request: Request, payload: DocumentIngestRequest = Body(...)) -> dict:
    _authorize(request, Role.admin)
    document = ingest_document(payload)
    return {"document": document.model_dump()}


@router.get("/")
@limiter.limit(rate_limits.read_endpoints)
async def list_all(request: Request) -> dict:
    _authorize(request, Role.readonly)
    docs = list_documents()
    return {"count": len(docs), "documents": [item.model_dump() for item in docs]}


@router.get("/{document_id}")
@limiter.limit(rate_limits.read_endpoints)
async def get_one(request: Request, document_id: str) -> dict:
    _authorize(request, Role.readonly)
    doc = get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"document": doc.model_dump()}


@router.get("/timeline/view")
@limiter.limit(rate_limits.read_endpoints)
async def timeline(request: Request, limit: int = 50) -> dict:
    _authorize(request, Role.readonly)
    return {"timeline": document_timeline(limit=max(1, min(limit, 500)))}


@router.post("/search")
@limiter.limit(rate_limits.read_endpoints)
async def search(request: Request, filters: DocumentSearchRequest = Body(...)) -> dict:
    _authorize(request, Role.readonly)
    results = search_documents(filters)
    return {"count": len(results), "documents": [item.model_dump() for item in results]}


@router.get("/insights/dashboard")
@limiter.limit(rate_limits.read_endpoints)
async def insights(request: Request) -> dict:
    _authorize(request, Role.readonly)
    return document_insights().model_dump()


@router.get("/links/{document_id}")
@limiter.limit(rate_limits.read_endpoints)
async def links(request: Request, document_id: str) -> dict:
    _authorize(request, Role.readonly)
    doc = get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"document_id": document_id, "links": doc.links}


@router.get("/integration/snapshot")
@limiter.limit(rate_limits.read_endpoints)
async def integration(request: Request) -> dict:
    _authorize(request, Role.readonly)
    return integration_snapshot().model_dump()


# ---------------------------------------------------------------------------
# Document Intelligence Endpoints (Phase 4 Schritt 2)
# ---------------------------------------------------------------------------

from fastapi.responses import StreamingResponse
from plugins.documents.backend.services.document_chat import stream_document_chat
from plugins.documents.backend.services.document_security import (
    DocumentEncryption, DocumentClassifier,
)
from plugins.documents.backend.services.document_rag import get_rag


@router.post("/{document_id}/chat")
@limiter.limit(rate_limits.write_endpoints)
async def document_chat(request: Request, document_id: str, body: dict = Body(...)) -> StreamingResponse:
    """Streamt eine Chat-Antwort für ein Dokument via RAG.

    PUBLIC → Claude API, CONFIDENTIAL → Ollama (lokal).
    """
    _authorize(request, Role.readonly)
    query = body.get("query", "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="query darf nicht leer sein")

    doc = get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Klassifizierung aus Dokument-Metadaten oder neu bestimmen
    classification = getattr(doc, "classification", "PUBLIC") or "PUBLIC"
    user_id = getattr(request.state, "user_id", "anonymous")

    return StreamingResponse(
        stream_document_chat(
            doc_id=document_id,
            classification=classification,
            query=query,
            user_id=user_id,
        ),
        media_type="text/event-stream",
    )


@router.get("/intelligence/status/{document_id}")
@limiter.limit(rate_limits.read_endpoints)
async def intelligence_status(request: Request, document_id: str) -> dict:
    """Gibt Processing-Status + Klassifizierung eines Dokuments zurück."""
    _authorize(request, Role.readonly)
    doc = get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    rag = get_rag()
    indexed_chunks = len(rag.search("_", doc_ids=[document_id], top_k=1))

    return {
        "document_id": document_id,
        "classification": getattr(doc, "classification", "unknown"),
        "encrypted": getattr(doc, "encrypted", False),
        "rag_indexed": indexed_chunks > 0,
        "status": getattr(doc, "status", "unknown"),
    }


@router.get("/intelligence/insights")
@limiter.limit(rate_limits.read_endpoints)
async def intelligence_insights(request: Request) -> dict:
    """Statistiken über alle verarbeiteten Dokumente."""
    _authorize(request, Role.readonly)
    docs = list_documents()
    total = len(docs)
    confidential = sum(1 for d in docs if getattr(d, "classification", "") == "CONFIDENTIAL")
    encrypted = sum(1 for d in docs if getattr(d, "encrypted", False))
    ready = sum(1 for d in docs if getattr(d, "status", "") == "ready")

    return {
        "total_documents": total,
        "confidential": confidential,
        "public": total - confidential,
        "encrypted": encrypted,
        "processing_ready": ready,
        "rag_coverage_pct": round(ready / total * 100, 1) if total > 0 else 0.0,
    }
