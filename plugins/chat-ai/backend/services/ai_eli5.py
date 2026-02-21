"""
AI-gestützte ELI5-Übersetzung via externer KI.

Cascade-Modus (Standard): OpenAI →  → lokaler Fallback.
Fällt bei Fehlern automatisch auf den nächsten Provider zurück.
"""

from __future__ import annotations

import json
import re

import httpx
import structlog

from app.core.settings import settings
from app.models.log import ELI5Translation, LogSeverity
from app.services.eli5_translator import translate_message as local_translate

logger = structlog.get_logger("bohub.ai_eli5")

# ── System-Prompt: DSM-fokussiert, ausführlich, mit Kontext ────────
SYSTEM_PROMPT = """\
Du bist der "Erklär-Bär" – ein freundlicher, kompetenter Assistent \
für Synology DiskStation NAS (DSM-Betriebssystem).

Deine Aufgabe: Erkläre technische Meldungen, Log-Einträge, \
Fehlermeldungen und DSM-Begriffe für Nicht-Techniker verständlich.

Regeln:
1. Antworte AUF DEUTSCH in einfacher, freundlicher Sprache
2. Erkläre ausführlich (4-8 Sätze), mit Analogien und Beispielen
3. Antworte im JSON-Format:
   {"explanation": "...", "emoji": "...", "tip": "...", "dsm_context": "..."}
4. "explanation": Ausführliche ELI5-Erklärung (Was passiert? Warum? Ist es schlimm?)
5. "emoji": Ein einzelnes passendes Emoji
6. "tip": Ein konkreter Handlungstipp für Synology DSM (oder null)
7. "dsm_context": Wo in DSM findet man das? (Menüpfad, z.B. "Systemsteuerung → Sicherheit")
8. Beziehe dich IMMER auf Synology NAS / DSM als Kontext
9. Kein Fachjargon ohne Erklärung
10. Bei Sicherheitsthemen: Immer auf 2FA, Auto-Block und Firewall hinweisen
"""

USER_PROMPT_LOG = """\
Erkläre diese Systemlog-Meldung von einem Synology NAS verständlich:

{message}
"""

USER_PROMPT_DSM = """\
Erkläre dieses DSM-Element / diese Frage zu einem Synology NAS:

{message}

Kontext: Der Benutzer hat auf der DSM-Weboberfläche auf dieses Element \
geklickt oder diese Frage gestellt. Erkläre was es ist, wofür man es \
braucht, und wo man es in DSM findet.
"""


# ── Provider-Konfigurationen ──────────────────────────────────────

PROVIDER_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1/chat/completions",
}


def _build_request(
    provider: str,
    api_key: str,
    model: str,
    message: str,
    is_dsm_query: bool = False,
) -> tuple[str, dict[str, str], dict]:
    """Baut URL, Headers und Payload für einen Provider."""
    prompt_template = USER_PROMPT_DSM if is_dsm_query else USER_PROMPT_LOG

    if settings.ai_base_url and provider in ("ollama", "openai"):
        url = settings.ai_base_url.rstrip("/") + "/chat/completions"
    else:
        url = PROVIDER_URLS.get(provider, PROVIDER_URLS["openai"])

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt_template.format(message=message)},
        ],
        "temperature": 0.3,
        "max_tokens": 500,
    }

    return url, headers, payload


def _parse_ai_response(content: str, original: str, severity: LogSeverity) -> ELI5Translation:
    """Parst die KI-Antwort in ein ELI5Translation-Objekt."""
    try:
        cleaned = content.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1]
            cleaned = cleaned.rsplit("```", 1)[0]
        data = json.loads(cleaned)

        return ELI5Translation(
            original=original,
            explanation=data.get("explanation", content),
            severity=severity,
            emoji=data.get("emoji", "🤖"),
            tip=data.get("tip"),
            dsm_context=data.get("dsm_context"),
        )
    except (json.JSONDecodeError, KeyError, IndexError):
        return ELI5Translation(
            original=original,
            explanation=content.strip(),
            severity=severity,
            emoji="🤖",
            tip=None,
        )


def _get_cascade_providers() -> list[tuple[str, str, str]]:
    """
    Gibt die Provider-Cascade zurück: [(provider, api_key, model), ...]
    Nur Provider mit gültigem API-Key werden einbezogen.
    """
    providers: list[tuple[str, str, str]] = []

    # OpenAI
    openai_key = settings.ai_api_key_openai or (
        settings.ai_api_key if settings.ai_provider == "openai" else ""
    )
    if openai_key:
        providers.append(("openai", openai_key, settings.ai_model))
        if settings.ai_model_openai_fallback:
            fallback = settings.ai_model_openai_fallback.strip()
            if fallback and fallback != settings.ai_model:
                providers.append(("openai", openai_key, fallback))

    # Ollama (braucht keinen echten Key, nur base_url)
    if settings.ai_base_url and settings.ai_provider in ("ollama", "cascade"):
        providers.append(("ollama", "ollama", settings.ai_model))

    return providers


async def _call_provider(
    provider: str,
    api_key: str,
    model: str,
    message: str,
    is_dsm_query: bool = False,
) -> ELI5Translation | None:
    """Ruft einen einzelnen AI-Provider auf. Gibt None bei Fehler zurück."""
    url, headers, payload = _build_request(provider, api_key, model, message, is_dsm_query)

    try:
        async with httpx.AsyncClient(timeout=settings.ai_timeout) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()

        data = response.json()
        content = data["choices"][0]["message"]["content"]
        logger.info("ai_eli5_success", provider=provider, model=model)

        from app.services.log_parser import classify_severity
        severity = classify_severity(message)
        return _parse_ai_response(content, message, severity)

    except Exception as exc:
        # Niemals API-Keys oder URLs mit Key in Logs schreiben.
        error = str(exc)
        if api_key:
            error = error.replace(api_key, "***")
        error = re.sub(r"(\\bkey=)[^&\\s]+", r"\\1***", error)
        logger.warning("ai_eli5_provider_failed", provider=provider, error=error)
        return None


async def ai_translate_message(
    message: str,
    severity: LogSeverity | None = None,
    is_dsm_query: bool = False,
) -> ELI5Translation:
    """
    Übersetzt via AI-Cascade: OpenAI →  → lokaler Fallback.

    Args:
        message: Log-Meldung oder DSM-Text
        severity: Optional vordefinierter Schweregrad
        is_dsm_query: True wenn es eine DSM-UI-Frage ist (kein Log)
    """
    # Bei provider="local" oder keinen Keys → direkt lokal
    if settings.ai_provider == "local":
        return local_translate(message)

    # Cascade: Alle konfigurierten Provider durchprobieren
    providers = _get_cascade_providers()

    if not providers:
        logger.info("ai_eli5_no_providers", reason="no API keys configured")
        return local_translate(message)

    for provider, api_key, model in providers:
        result = await _call_provider(provider, api_key, model, message, is_dsm_query)
        if result:
            return result

    # Alle Provider fehlgeschlagen → lokaler Fallback
    logger.warning("ai_eli5_all_failed", providers=[p[0] for p in providers])
    return local_translate(message)


async def ai_translate_messages(
    messages: list[tuple[str, LogSeverity]],
) -> list[ELI5Translation]:
    """Übersetzt mehrere Nachrichten via AI-Cascade."""
    results: list[ELI5Translation] = []
    for message, severity in messages:
        translation = await ai_translate_message(message, severity)
        results.append(translation)
    return results
