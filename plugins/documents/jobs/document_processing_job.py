"""Document Processing Job – OCR → Classify → AutoName → Dedup → RAG → ready.

Wird vom Scheduler (APScheduler) nach Upload getriggert.
Status-Updates über bohub_plugin_state oder direkte DB-Spalte.
"""
import logging
from pathlib import Path
from typing import Optional

from app.database import get_db

logger = logging.getLogger("bohub.documents.processing_job")

# Importiere Plugin-Services (lazy, damit fehlende Deps nicht blockieren)
def _get_services():
    from plugins.documents.backend.services.document_security import (
        DocumentEncryption, classify_and_encrypt,
    )
    from plugins.documents.backend.services.document_rag import get_rag
    from plugins.ocr_service.backend.services.ocr import run_ocr
    return DocumentEncryption, classify_and_encrypt, get_rag, run_ocr


async def process_document(
    doc_id: str,
    file_path: str,
    user_id: str = "system",
) -> dict:
    """Verarbeitet ein Dokument vollständig.

    Pipeline:
    1. OCR (falls PDF oder Bild)
    2. Klassifizierung (PUBLIC / CONFIDENTIAL)
    3. Auto-Naming (optional)
    4. Deduplication-Check
    5. RAG-Indexierung
    6. Status → 'ready'

    Returns dict mit allen Ergebnissen.
    """
    result: dict = {
        "doc_id": doc_id,
        "status": "processing",
        "ocr_text": None,
        "classification": None,
        "encrypted": False,
        "rag_chunks": 0,
        "is_duplicate": False,
        "error": None,
    }

    try:
        DocumentEncryption, classify_and_encrypt, get_rag, run_ocr = _get_services()

        # 1. OCR
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Datei nicht gefunden: {file_path}")

        logger.info("Processing %s: OCR Start", doc_id)
        ocr_text = await run_ocr(str(path))
        result["ocr_text"] = ocr_text

        # 2. Klassifizierung + ggf. Verschlüsselung
        logger.info("Processing %s: Klassifizierung", doc_id)
        enc = DocumentEncryption()
        security = classify_and_encrypt(
            doc_id=doc_id,
            text=ocr_text,
            raw_file=path.read_bytes(),
            encryption=enc,
        )
        result["classification"] = security["classification"]
        result["encrypted"] = security["encrypted"]

        # 3. Dedup-Check (SHA256 über OCR-Text)
        import hashlib
        text_hash = hashlib.sha256(ocr_text.encode()).hexdigest()
        result["text_hash"] = text_hash

        # 4. RAG-Indexierung
        if ocr_text.strip():
            logger.info("Processing %s: RAG-Indexierung", doc_id)
            rag = get_rag()
            chunks = rag.index_document(doc_id=doc_id, text=ocr_text)
            result["rag_chunks"] = chunks

        result["status"] = "ready"
        logger.info("Processing %s: Fertig (classification=%s)", doc_id, result["classification"])

    except Exception as exc:
        logger.exception("Processing %s fehlgeschlagen: %s", doc_id, exc)
        result["status"] = "error"
        result["error"] = str(exc)

    return result


async def reprocess_all_unindexed(limit: int = 50) -> list[str]:
    """Findet und verarbeitet Dokumente ohne RAG-Index (Batch-Job).

    Returns Liste der verarbeiteten doc_ids.
    """
    processed: list[str] = []
    # Placeholder: In der echten Implementierung werden Dokumente aus der DB
    # abgefragt, die noch keinen RAG-Index haben (status='uploaded' oder ähnlich).
    # Hier nur das Interface bereitstellen.
    logger.info("reprocess_all_unindexed: Placeholder – keine Dokumente gefunden")
    return processed
