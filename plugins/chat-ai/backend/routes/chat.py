import asyncio

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.limiting import limiter, rate_limits
from app.database import get_session
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.chat import ChatMessageRequest, ChatMessageResponse
from app.services.action_executor import execute_action, validate_action_plan
from app.services.context_builder import build_context
from app.services.intent_router import route_intent
from app.services.knowledge_manager import get_rag_context
from app.services.llm_client import ask_llm
from app.services.prompt_sanitizer import sanitize_prompt

router = APIRouter(prefix="/api/chat", tags=["chat"], dependencies=[Depends(require_role(Role.user))])


@router.post("/message", response_model=ChatMessageResponse)
@limiter.limit(rate_limits.write_endpoints)
async def chat_message(
    request: Request,
    payload: ChatMessageRequest = Body(...),
    db: AsyncSession = Depends(get_session),
) -> ChatMessageResponse:
    # 15-A: Prompt-Injection-Schutz
    sanitized = sanitize_prompt(payload.message)

    rag_context = ""
    try:
        # Fail-open: RAG darf den Chat nicht blockieren (z.B. wenn DB/Tables fehlen).
        rag_context = await asyncio.wait_for(get_rag_context(db, sanitized), timeout=2.5)
    except Exception:
        rag_context = ""

    context = build_context(payload.user_id, payload.context, rag_context=rag_context)
    plan = validate_action_plan(route_intent(sanitized))
    execute_action(plan)
    llm_result = await ask_llm(sanitized, context)
    return ChatMessageResponse(
        response=llm_result["response"],
        provider=llm_result["provider"],
        model=llm_result["model"],
        sanitized_prompt=sanitized,
        action_plan=plan,
        rag_context=context.get("rag_context") or None,
    )
