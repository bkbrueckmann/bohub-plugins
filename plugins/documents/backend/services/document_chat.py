"""Document Chat – LLM-Routing + RAG + Audit-Logging.

Regel: PUBLIC → Claude API, CONFIDENTIAL → Ollama (NIEMALS umgekehrt).
Streaming via StreamingResponse. Jede Query wird auditiert.
"""
import json
import os
import time
from typing import AsyncGenerator

import httpx

from plugins.documents.backend.services.document_rag import get_rag
from app.services.audit_service import append_audit_event

OLLAMA_URL = os.getenv("BOHUB_LOCAL_LLM_URL", "http://ollama:11434")
OLLAMA_MODEL = os.getenv("BOHUB_LOCAL_LLM_MODEL", "llama3.2:3b")
CLAUDE_API_URL = "https://api.anthropic.com/v1/messages"
CLAUDE_MODEL = os.getenv("BOHUB_CLAUDE_MODEL", "claude-haiku-4-5-20251001")
CLAUDE_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

MAX_CONTEXT_CHUNKS = 5
MAX_CONTEXT_CHARS = 8000


def _build_system_prompt(context_chunks: list[dict], classification: str) -> str:
    context_text = "\n\n---\n\n".join(c["chunk"] for c in context_chunks[:MAX_CONTEXT_CHUNKS])
    if len(context_text) > MAX_CONTEXT_CHARS:
        context_text = context_text[:MAX_CONTEXT_CHARS] + "\n[...gekürzt]"

    return (
        f"Du bist ein Assistent für BOHUB-Dokumente (Klassifizierung: {classification}).\n"
        "Beantworte Fragen ausschließlich auf Basis des folgenden Dokument-Kontexts.\n"
        "Falls die Antwort nicht im Kontext enthalten ist, sage das klar.\n\n"
        f"Kontext:\n{context_text}"
    )


async def _stream_ollama(system: str, query: str) -> AsyncGenerator[str, None]:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": query},
        ],
        "stream": True,
    }
    async with httpx.AsyncClient(timeout=120) as client:
        async with client.stream("POST", f"{OLLAMA_URL}/api/chat", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    token = data.get("message", {}).get("content", "")
                    if token:
                        yield token
                except json.JSONDecodeError:
                    continue


async def _stream_claude(system: str, query: str) -> AsyncGenerator[str, None]:
    if not CLAUDE_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY nicht gesetzt.")
    headers = {
        "x-api-key": CLAUDE_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": CLAUDE_MODEL,
        "max_tokens": 2048,
        "stream": True,
        "system": system,
        "messages": [{"role": "user", "content": query}],
    }
    async with httpx.AsyncClient(timeout=120) as client:
        async with client.stream("POST", CLAUDE_API_URL, headers=headers, json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                raw = line[6:]
                if raw == "[DONE]":
                    break
                try:
                    data = json.loads(raw)
                    if data.get("type") == "content_block_delta":
                        token = data.get("delta", {}).get("text", "")
                        if token:
                            yield token
                except json.JSONDecodeError:
                    continue


async def stream_document_chat(
    doc_id: str,
    classification: str,
    query: str,
    user_id: str = "system",
) -> AsyncGenerator[str, None]:
    """Haupt-Chat-Stream. Wählt LLM basierend auf Klassifizierung.

    PUBLIC  → Claude API
    CONFIDENTIAL → Ollama (lokal, kein Cloud-Aufruf)
    """
    # RAG-Kontext holen
    rag = get_rag()
    context_chunks = rag.search(query, doc_ids=[doc_id])

    system_prompt = _build_system_prompt(context_chunks, classification)
    model_used = ""
    full_response = ""
    t_start = time.monotonic()

    try:
        if classification == "CONFIDENTIAL":
            # CONFIDENTIAL → NUR Ollama, niemals Claude
            model_used = f"ollama/{OLLAMA_MODEL}"
            async for token in _stream_ollama(system_prompt, query):
                full_response += token
                yield token
        else:
            # PUBLIC → Claude API
            model_used = f"claude/{CLAUDE_MODEL}"
            async for token in _stream_claude(system_prompt, query):
                full_response += token
                yield token

    finally:
        elapsed = round(time.monotonic() - t_start, 2)
        # Audit-Log: Query + Response + Model + Dauer
        try:
            append_audit_event(
                event_type="document_chat",
                user_id=user_id,
                details={
                    "doc_id": doc_id,
                    "classification": classification,
                    "model": model_used,
                    "query_len": len(query),
                    "response_len": len(full_response),
                    "elapsed_s": elapsed,
                    "context_chunks": len(context_chunks),
                },
            )
        except Exception:
            pass  # Audit-Fehler darf Chat nicht blockieren
