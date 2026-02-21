"""Document RAG – Retrieval-Augmented Generation mit ChromaDB.

Chunking (500 Token), sentence-transformers Embeddings,
ChromaDB persistiert in /bohub-data/cache/embeddings/.
"""
import os
import re
from pathlib import Path
from typing import Optional

EMBEDDINGS_PATH = Path(os.getenv("BOHUB_DATA_PATH", "/bohub-data")) / "cache" / "embeddings"
CHUNK_SIZE = 500      # Tokens (grobe Schätzung: 1 Token ≈ 4 Zeichen)
CHUNK_OVERLAP = 50
TOP_K = 5


def _lazy_imports():
    """Lazy-Import damit der Service startet auch wenn nicht installiert."""
    try:
        import chromadb
        from sentence_transformers import SentenceTransformer
        return chromadb, SentenceTransformer
    except ImportError as e:
        raise RuntimeError(
            f"RAG-Abhängigkeiten fehlen: {e}. "
            "Bitte 'pip install chromadb sentence-transformers' ausführen."
        ) from e


def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Teilt Text in überlappende Chunks (Token-Schätzung via Zeichen)."""
    char_size = chunk_size * 4
    char_overlap = overlap * 4
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + char_size
        chunk = text[start:end]
        # Sauber an Satz-/Wortgrenzen schneiden
        if end < len(text):
            last_period = chunk.rfind(". ")
            if last_period > char_size // 2:
                chunk = chunk[: last_period + 1]
        chunks.append(chunk.strip())
        start += char_size - char_overlap
    return [c for c in chunks if c]


class DocumentRag:
    """Verwaltet ChromaDB-Sammlung und Embedding-Erstellung pro Dokument."""

    def __init__(self) -> None:
        chromadb, SentenceTransformer = _lazy_imports()
        EMBEDDINGS_PATH.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(EMBEDDINGS_PATH))
        self._model = SentenceTransformer("all-MiniLM-L6-v2")
        self._collection = self._client.get_or_create_collection(
            name="bohub_documents",
            metadata={"hnsw:space": "cosine"},
        )

    def index_document(self, doc_id: str, text: str) -> int:
        """Erstellt Embeddings für ein Dokument und speichert sie.

        Löscht ggf. bestehende Chunks für diese doc_id und re-indiziert.
        Returns Anzahl der erzeugten Chunks.
        """
        # Alte Chunks löschen
        existing = self._collection.get(where={"doc_id": doc_id})
        if existing["ids"]:
            self._collection.delete(ids=existing["ids"])

        chunks = _chunk_text(text)
        if not chunks:
            return 0

        embeddings = self._model.encode(chunks, show_progress_bar=False).tolist()
        ids = [f"{doc_id}_chunk_{i}" for i in range(len(chunks))]
        metadatas = [{"doc_id": doc_id, "chunk_index": i} for i in range(len(chunks))]

        self._collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=chunks,
            metadatas=metadatas,
        )
        return len(chunks)

    def search(self, query: str, doc_ids: Optional[list[str]] = None, top_k: int = TOP_K) -> list[dict]:
        """Sucht semantisch ähnliche Chunks.

        Returns Liste von {doc_id, chunk, score}.
        """
        query_embedding = self._model.encode([query]).tolist()
        where = {"doc_id": {"$in": doc_ids}} if doc_ids else None

        results = self._collection.query(
            query_embeddings=query_embedding,
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        hits: list[dict] = []
        for i, chunk in enumerate(results["documents"][0]):
            hits.append({
                "doc_id": results["metadatas"][0][i]["doc_id"],
                "chunk": chunk,
                "score": 1.0 - results["distances"][0][i],  # cosine → similarity
            })
        return hits

    def delete_document(self, doc_id: str) -> None:
        """Löscht alle Chunks für ein Dokument aus dem Index."""
        existing = self._collection.get(where={"doc_id": doc_id})
        if existing["ids"]:
            self._collection.delete(ids=existing["ids"])


# Singleton-Instanz (wird lazy erstellt)
_rag_instance: Optional[DocumentRag] = None


def get_rag() -> DocumentRag:
    global _rag_instance
    if _rag_instance is None:
        _rag_instance = DocumentRag()
    return _rag_instance
