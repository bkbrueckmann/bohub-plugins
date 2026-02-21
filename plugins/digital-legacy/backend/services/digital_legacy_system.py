from __future__ import annotations

from datetime import datetime, timedelta
from statistics import mean
from typing import Any

from app.core.settings import read_secret_file
from app.services.settings_service import get_settings

_LEGACY_STATE: dict[str, list[dict[str, Any]]] = {
    "assets": [
        {"asset_id": "asset-1", "type": "credentials", "priority": "high", "owner": "primary"},
        {"asset_id": "asset-2", "type": "documents", "priority": "high", "owner": "primary"},
        {"asset_id": "asset-3", "type": "subscriptions", "priority": "medium", "owner": "shared"},
    ],
    "key_shares": [],
    "access_events": [],
    "testament_versions": [],
    "posthumous_messages": [],
    "emergency_events": [],
}


def _now() -> str:
    return datetime.utcnow().isoformat()


def _cfg() -> dict[str, Any]:
    return get_settings("legacy")


def _bool_secret(ref: str) -> bool:
    ref_s = str(ref or "").strip()
    if not ref_s:
        return False
    return bool((read_secret_file(ref_s) or "").strip())


def legacy_data_structuring() -> dict[str, Any]:
    cfg = _cfg()
    assets = list(_LEGACY_STATE["assets"])
    by_type: dict[str, int] = {}
    for asset in assets:
        key = str(asset.get("type", "unknown"))
        by_type[key] = by_type.get(key, 0) + 1
    return {
        "generated_at": _now(),
        "asset_count": len(assets),
        "asset_types": by_type,
        "dead_mans_switch_days": int(cfg.get("dead_mans_switch_days", 90)),
        "legacy_vault_enabled": bool(cfg.get("legacy_vault_enabled", False)),
    }


def secure_key_distribution() -> dict[str, Any]:
    cfg = _cfg()
    distribution_cfg = cfg.get("key_distribution", {})
    shares = int(distribution_cfg.get("shares", 5))
    threshold = int(distribution_cfg.get("threshold", 3))
    algorithm = str(distribution_cfg.get("algorithm", "shamir")).strip() or "shamir"

    if not _LEGACY_STATE["key_shares"]:
        _LEGACY_STATE["key_shares"] = [
            {
                "share_id": f"share-{idx+1}",
                "holder": f"trusted-contact-{idx+1}",
                "created_at": _now(),
                "status": "sealed",
            }
            for idx in range(max(1, shares))
        ]

    return {
        "generated_at": _now(),
        "algorithm": algorithm,
        "shares_total": len(_LEGACY_STATE["key_shares"]),
        "threshold_required": max(1, min(threshold, len(_LEGACY_STATE["key_shares"]))),
        "shares": list(_LEGACY_STATE["key_shares"]),
        "note": "Schluesselverteilung bleibt im Assist-Modus und wird nie automatisch freigegeben.",
    }


def inheritance_access_control(
    actor_role: str = "readonly",
    mfa_verified: bool = False,
    event: str = "read",
) -> dict[str, Any]:
    cfg = _cfg()
    access_cfg = cfg.get("inheritance_access", {})
    allowed_roles = [
        str(item).strip().lower()
        for item in access_cfg.get("allowed_roles", ["admin", "executor"])
        if str(item).strip()
    ]
    actor = str(actor_role).strip().lower()
    require_mfa = bool(access_cfg.get("require_mfa", True))
    allowed = actor in allowed_roles and (not require_mfa or bool(mfa_verified))

    access_event = {
        "timestamp": _now(),
        "actor_role": actor,
        "event": str(event).strip() or "read",
        "mfa_verified": bool(mfa_verified),
        "allowed": allowed,
    }
    _LEGACY_STATE["access_events"].append(access_event)

    return {
        "allowed": allowed,
        "actor_role": actor,
        "event": access_event["event"],
        "mfa_required": require_mfa,
        "allowed_roles": allowed_roles,
        "reason": "policy_granted" if allowed else "policy_denied",
    }


def digital_testament_generator(include_assets: bool = True) -> dict[str, Any]:
    base = legacy_data_structuring()
    disclaimer = "Kein rechtsgueltiges Testament. Nur strukturierte Vorbereitung."
    testament = {
        "version": f"testament-{len(_LEGACY_STATE['testament_versions']) + 1}",
        "generated_at": _now(),
        "disclaimer": disclaimer,
        "sections": [
            "Persoenliche Hinweise",
            "Digitale Konten und Zugriffe",
            "Dokumentenablage",
            "Notfallkontakt und Freigabeprozess",
        ],
        "asset_summary": base["asset_types"] if include_assets else {},
    }
    _LEGACY_STATE["testament_versions"].append(testament)
    return testament


def schedule_posthumous_message(recipient: str, message: str, deliver_in_days: int = 30) -> dict[str, Any]:
    entry = {
        "id": f"msg-{len(_LEGACY_STATE['posthumous_messages']) + 1}",
        "recipient": recipient.strip(),
        "message": message.strip()[:2000],
        "deliver_at": (datetime.utcnow() + timedelta(days=max(0, int(deliver_in_days)))).isoformat(),
        "created_at": _now(),
        "status": "scheduled",
    }
    _LEGACY_STATE["posthumous_messages"].append(entry)
    return entry


def list_posthumous_messages() -> dict[str, Any]:
    return {
        "count": len(_LEGACY_STATE["posthumous_messages"]),
        "items": list(_LEGACY_STATE["posthumous_messages"][-200:]),
    }


def legacy_vault_overview() -> dict[str, Any]:
    cfg = _cfg()
    death_cfg = cfg.get("death_records", {})
    notary_cfg = cfg.get("notary_register", {})

    return {
        "generated_at": _now(),
        "enabled": bool(cfg.get("legacy_vault_enabled", False)),
        "encryption_profile": str(cfg.get("encryption_profile", "aes256-gcm")),
        "keychain_items": len(_LEGACY_STATE["assets"]),
        "api_connectors": {
            "death_records_configured": _bool_secret(death_cfg.get("api_key_secret", "")),
            "notary_register_configured": _bool_secret(notary_cfg.get("api_key_secret", "")),
        },
    }


def emergency_access_protocol(trigger: bool = False, code_verified: bool = False) -> dict[str, Any]:
    cfg = _cfg()
    access_cfg = cfg.get("emergency_access", {})
    require_code = bool(access_cfg.get("require_code", True))
    triggered = bool(trigger) and (bool(code_verified) or not require_code)
    event = {
        "timestamp": _now(),
        "trigger_requested": bool(trigger),
        "code_verified": bool(code_verified),
        "triggered": triggered,
    }
    _LEGACY_STATE["emergency_events"].append(event)
    return {
        "triggered": triggered,
        "require_code": require_code,
        "dead_mans_switch_days": int(cfg.get("dead_mans_switch_days", 90)),
        "last_event": event,
        "message": "Emergency access aktiviert." if triggered else "Emergency access nicht aktiviert.",
    }


def legacy_audit_and_verification() -> dict[str, Any]:
    access_events = list(_LEGACY_STATE["access_events"])
    denied = len([item for item in access_events if not bool(item.get("allowed"))])
    allowed = len(access_events) - denied
    policy_score = 1.0 if not access_events else max(0.0, min(1.0, allowed / max(1, len(access_events))))
    return {
        "generated_at": _now(),
        "access_events": len(access_events),
        "allowed_events": allowed,
        "denied_events": denied,
        "posthumous_messages": len(_LEGACY_STATE["posthumous_messages"]),
        "testament_versions": len(_LEGACY_STATE["testament_versions"]),
        "policy_score": round(policy_score, 3),
    }


def final_continuity_ai() -> dict[str, Any]:
    audit = legacy_audit_and_verification()
    vault = legacy_vault_overview()
    confidence = mean(
        [
            audit["policy_score"],
            1.0 if vault["enabled"] else 0.5,
            1.0 if vault["api_connectors"]["notary_register_configured"] else 0.6,
        ]
    )
    actions = [
        "Testament-Entwurf quartalsweise pruefen.",
        "Notfallkontakte und Schluesselteile halbjaehrlich validieren.",
        "Legacy-Zugriffsprotokoll monatlich auditieren.",
    ]
    return {
        "generated_at": _now(),
        "confidence": round(max(0.0, min(1.0, confidence)), 3),
        "recommended_actions": actions,
    }


def digital_legacy_integration() -> dict[str, Any]:
    return {
        "generated_at": _now(),
        "structure": legacy_data_structuring(),
        "key_distribution": secure_key_distribution(),
        "vault": legacy_vault_overview(),
        "audit": legacy_audit_and_verification(),
        "continuity_ai": final_continuity_ai(),
        "posthumous_messages": list_posthumous_messages(),
        "security": {
            "testament_disclaimer_enabled": True,
            "dead_mans_switch_enabled": True,
            "auto_release_enabled": False,
        },
    }


def reset_digital_legacy_state() -> None:
    _LEGACY_STATE["key_shares"].clear()
    _LEGACY_STATE["access_events"].clear()
    _LEGACY_STATE["testament_versions"].clear()
    _LEGACY_STATE["posthumous_messages"].clear()
    _LEGACY_STATE["emergency_events"].clear()
