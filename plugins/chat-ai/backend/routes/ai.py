from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.log import LogSeverity
from app.services.ai_eli5 import _call_provider
from app.core.settings import settings


router = APIRouter(prefix="/api/ai", tags=["ai"], dependencies=[Depends(require_role(Role.admin))])


@router.get("/test")
@limiter.limit(rate_limits.read_endpoints)
async def test_ai_providers(request: Request) -> dict:
    """
    Dev/Admin Endpoint: macht eine minimale Testanfrage an alle konfigurierten KI-Provider.

    Gibt bewusst keine Secrets zurück, nur OK/Fehler und Metadaten.
    """
    payload = "Test: Bitte erklaere kurz, was ein Docker-Container ist."

    results: dict[str, dict] = {}

    for provider, key, model in (("openai", settings.ai_api_key_openai, settings.ai_model),):
        started = time.monotonic()
        ok = False
        error: str | None = None
        try:
            if not str(key or "").strip():
                raise ValueError("API key fehlt/leer")
            res = await _call_provider(
                provider=provider,
                api_key=str(key),
                model=str(model),
                message=payload,
                is_dsm_query=False,
            )
            ok = bool(res and (res.explanation or "").strip())
            if not ok:
                error = "empty response"
        except Exception as exc:  # pragma: no cover
            error = str(exc)
        finally:
            elapsed_ms = int((time.monotonic() - started) * 1000)

        results[provider] = {
            "ok": ok,
            "model": str(model),
            "elapsed_ms": elapsed_ms,
            "error": error,
        }

    # Zusätzlich: Cascade-Path einmal durchlaufen (falls provider=cascade gesetzt ist)
    cascade_started = time.monotonic()
    cascade_ok = False
    cascade_error: str | None = None
    try:
        from app.services.ai_eli5 import ai_translate_message

        res = await ai_translate_message(payload, severity=LogSeverity.INFO)
        cascade_ok = bool((res.explanation or "").strip())
    except Exception as exc:  # pragma: no cover
        cascade_error = str(exc)

    results["cascade"] = {
        "ok": cascade_ok,
        "provider_mode": settings.ai_provider,
        "elapsed_ms": int((time.monotonic() - cascade_started) * 1000),
        "error": cascade_error,
    }

    return {"results": results}
