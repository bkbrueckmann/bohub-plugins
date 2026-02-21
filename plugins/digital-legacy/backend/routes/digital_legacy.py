from __future__ import annotations

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel, Field

from app.middleware.auth import require_role
from app.models.auth import Role
from app.services.continuity_ai import final_continuity_ai
from app.services.digital_legacy_system import digital_legacy_integration, reset_digital_legacy_state
from app.services.emergency_access import emergency_access_protocol
from app.services.inheritance_access import inheritance_access_control
from app.services.key_distribution import secure_key_distribution
from app.services.legacy_audit import legacy_audit_and_verification
from app.services.legacy_structurer import legacy_data_structuring
from app.services.legacy_vault import legacy_vault_overview
from app.services.posthumous_messages import list_posthumous_messages, schedule_posthumous_message
from app.services.testament_generator import digital_testament_generator

router = APIRouter(
    prefix="/api/digital-legacy",
    tags=["digital-legacy"],
    dependencies=[Depends(require_role(Role.readonly))],
)


class PosthumousMessageRequest(BaseModel):
    recipient: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=2000)
    deliver_in_days: int = Field(default=30, ge=0, le=3650)


class EmergencyAccessRequest(BaseModel):
    trigger: bool = True
    code_verified: bool = False


@router.get("/structure")
async def structure() -> dict:
    return legacy_data_structuring()


@router.get("/key-distribution")
async def key_distribution() -> dict:
    return secure_key_distribution()


@router.get("/inheritance-access")
async def inheritance_access(
    actor_role: str = "readonly",
    mfa_verified: bool = False,
    event: str = "read",
) -> dict:
    return inheritance_access_control(actor_role=actor_role, mfa_verified=mfa_verified, event=event)


@router.get("/testament")
async def testament(include_assets: bool = True) -> dict:
    return digital_testament_generator(include_assets=include_assets)


@router.get("/posthumous/messages")
async def posthumous_messages() -> dict:
    return list_posthumous_messages()


@router.post("/posthumous/messages", dependencies=[Depends(require_role(Role.user))])
async def post_posthumous_message(payload: PosthumousMessageRequest) -> dict:
    return schedule_posthumous_message(
        recipient=payload.recipient,
        message=payload.message,
        deliver_in_days=payload.deliver_in_days,
    )


@router.get("/vault")
async def vault() -> dict:
    return legacy_vault_overview()


@router.post("/emergency-access", dependencies=[Depends(require_role(Role.admin))])
async def post_emergency_access(payload: EmergencyAccessRequest = Body(...)) -> dict:
    return emergency_access_protocol(trigger=payload.trigger, code_verified=payload.code_verified)


@router.get("/audit")
async def audit() -> dict:
    return legacy_audit_and_verification()


@router.get("/continuity")
async def continuity() -> dict:
    return final_continuity_ai()


@router.get("/integration")
async def integration() -> dict:
    return digital_legacy_integration()


@router.get("/wiring-check")
async def wiring_check() -> dict:
    structure = legacy_data_structuring()
    key_distribution = secure_key_distribution()
    inheritance = inheritance_access_control(actor_role="readonly", mfa_verified=False, event="wiring_check")
    testament = digital_testament_generator(include_assets=False)
    messages = list_posthumous_messages()
    vault = legacy_vault_overview()
    emergency = emergency_access_protocol(trigger=False, code_verified=False)
    audit = legacy_audit_and_verification()
    continuity = final_continuity_ai()
    return {
        "status": "ok",
        "modules": {
            "legacy_structurer": bool(structure),
            "key_distribution": bool(key_distribution),
            "inheritance_access": bool(inheritance),
            "testament_generator": bool(testament),
            "posthumous_messages": bool(messages),
            "legacy_vault": bool(vault),
            "emergency_access": bool(emergency),
            "legacy_audit": bool(audit),
            "continuity_ai": bool(continuity),
        },
        "snapshot": {
            "structure": structure,
            "key_distribution": key_distribution,
            "inheritance_access": inheritance,
            "testament": testament,
            "posthumous_messages": messages,
            "vault": vault,
            "emergency_access": emergency,
            "audit": audit,
            "continuity": continuity,
        },
    }


@router.post("/reset", dependencies=[Depends(require_role(Role.admin))])
async def reset() -> dict:
    reset_digital_legacy_state()
    return {"status": "ok"}
