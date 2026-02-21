"""Log analysis and ELI5 translation endpoints (from app/api/logs.py)

Provides log parsing and AI-powered explanation capabilities.
These endpoints support system troubleshooting and DSM knowledge integration.
"""
from fastapi import APIRouter, Body, Depends, Request

from app.core.logging import get_security_logger
from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.log import (
    LogExplainEntry,
    LogExplainRequest,
    LogExplainResponse,
    LogSeverity,
)
from app.services.eli5_translator import translate_message
from app.services.ai_eli5 import ai_translate_message
from app.services.log_parser import parse_log_text
from app.services.dsm_knowledge import lookup_or_search, lookup_dsm_concept, get_kb_url

router = APIRouter(prefix="/api/logs", tags=["logs"], dependencies=[Depends(require_role(Role.readonly))])
security_log = get_security_logger()


@router.post("/explain", response_model=LogExplainResponse)
@limiter.limit(rate_limits.read_endpoints)
async def explain_logs(request: Request, payload: LogExplainRequest = Body(...)) -> LogExplainResponse:
    """
    Parse log text and return ELI5 explanations.

    Takes multiline syslog text, parses each line and
    translates messages into understandable German explanations.
    """
    security_log.info("logs_explain_request", text_length=len(payload.text))

    # Detect and remove "ELI5:" prefix (comes from the extension)
    text = payload.text
    eli5_mode = False
    cleaned_lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("ELI5:"):
            eli5_mode = True
            stripped = stripped[5:].strip()
        if stripped:
            cleaned_lines.append(stripped)
    clean_text = "\n".join(cleaned_lines)

    entries = parse_log_text(clean_text, year=payload.year)

    explained: list[LogExplainEntry] = []
    error_count = 0
    warning_count = 0

    if not entries and clean_text:
        # No syslog recognized – AI + DSM Knowledge Base fallback
        knowledge = lookup_or_search(clean_text)

        if payload.use_ai:
            # Use AI for detailed explanation
            ai_result = await ai_translate_message(
                clean_text, severity=LogSeverity.INFO, is_dsm_query=True
            )
            # Combine AI explanation + static KB URL
            explained.append(
                LogExplainEntry(
                    timestamp="",
                    service="🤖 AI Erklär-Bär",
                    severity=LogSeverity.INFO,
                    original=clean_text[:200],
                    explanation=ai_result.explanation,
                    emoji=ai_result.emoji,
                    tip=ai_result.tip or knowledge.tip,
                    dsm_context=ai_result.dsm_context or knowledge.dsm_context,
                    kb_url=knowledge.kb_url,
                )
            )
        else:
            # Static DSM Knowledge only
            explained.append(
                LogExplainEntry(
                    timestamp="",
                    service="DSM Knowledge",
                    severity=LogSeverity.INFO,
                    original=clean_text[:200],
                    explanation=knowledge.explanation,
                    emoji=knowledge.emoji,
                    tip=knowledge.tip,
                    dsm_context=knowledge.dsm_context,
                    kb_url=knowledge.kb_url,
                )
            )

        summary = f"📖 {knowledge.title}"
        security_log.info(
            "logs_dsm_knowledge_fallback",
            query=clean_text[:100],
            title=knowledge.title,
            used_ai=payload.use_ai,
        )
        return LogExplainResponse(
            entries=explained,
            summary=summary,
            total=1,
            errors=0,
            warnings=0,
        )

    for entry in entries:
        if payload.use_ai:
            translation = await ai_translate_message(entry.message, entry.severity)
            # Supplement AI result with static KB link
            static = translate_message(entry.message, eli5_mode=eli5_mode)
            kb_url = translation.kb_url or static.kb_url
        else:
            translation = translate_message(entry.message, eli5_mode=eli5_mode)
            kb_url = translation.kb_url

        if entry.severity in (LogSeverity.ERROR, LogSeverity.CRITICAL):
            error_count += 1
        elif entry.severity == LogSeverity.WARNING:
            warning_count += 1

        explained.append(
            LogExplainEntry(
                timestamp=entry.timestamp,
                service=entry.service,
                severity=entry.severity,
                original=entry.message,
                explanation=translation.explanation,
                emoji=translation.emoji,
                tip=translation.tip,
                dsm_context=translation.dsm_context,
                kb_url=kb_url,
            )
        )

    # Generate summary
    total = len(explained)
    if error_count == 0 and warning_count == 0:
        summary = f"✅ Alles gut! {total} Log-Einträge analysiert – keine Probleme gefunden."
    elif error_count > 0:
        summary = (
            f"🔴 {error_count} Fehler und {warning_count} Warnungen "
            f"in {total} Log-Einträgen gefunden."
        )
    else:
        summary = (
            f"⚠️ {warning_count} Warnungen in {total} Log-Einträgen gefunden – "
            f"keine kritischen Fehler."
        )

    security_log.info(
        "logs_explained",
        total=total,
        errors=error_count,
        warnings=warning_count,
    )

    return LogExplainResponse(
        entries=explained,
        summary=summary,
        total=total,
        errors=error_count,
        warnings=warning_count,
    )


@router.post("/parse")
@limiter.limit(rate_limits.read_endpoints)
async def parse_logs(request: Request, payload: LogExplainRequest = Body(...)) -> dict:
    """
    Parse log text and return structured entries (without ELI5).
    """
    security_log.info("logs_parse_request", text_length=len(payload.text))
    entries = parse_log_text(payload.text, year=payload.year)
    return {"entries": [e.model_dump() for e in entries], "total": len(entries)}
