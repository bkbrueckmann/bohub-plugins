"""PII Detector – erkennt personenbezogene Daten in Texten.

Patterns: Email, IBAN, TaxID, SSN, Phone DE, API-Keys, Passwörter.
Wird von documents-Plugin genutzt (document_security.py → classify + encrypt).
"""
from pathlib import Path
import re
from typing import NamedTuple

import yaml

from app.models.privacy import PrivacyFinding

_CONFIG_PATH = Path("config/privacy_patterns.yaml")

# Built-in PII patterns (unabhängig von YAML-Config)
_BUILTIN_PATTERNS: dict[str, str] = {
    # E-Mail
    "email": r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}",
    # Deutsche IBAN
    "iban_de": r"\bDE\d{2}[\s]?\d{4}[\s]?\d{4}[\s]?\d{4}[\s]?\d{4}[\s]?\d{2}\b",
    # Steueridentifikationsnummer DE (11 Ziffern)
    "tax_id_de": r"\b[1-9]\d{10}\b",
    # Sozialversicherungsnummer DE (12 Ziffern mit Buchstaben)
    "ssn_de": r"\b\d{2}[\s]?\d{6}[A-Z]\d{3}\b",
    # Deutsche Telefonnummern
    "phone_de": r"(?:\+49|0049|0)[\s\-]?(?:\d[\s\-]?){9,14}\d",
    # API-Keys (generisch: Bearer-Token / lange alphanumerische Strings)
    "api_key": r"(?:api[_\-]?key|apikey|bearer|token)[=:\s\"']+([A-Za-z0-9\-_\.]{20,})",
    # Passwörter in Config/Code (password = "xyz")
    "password_literal": r"(?:password|passwd|pwd|secret|credentials)[=:\s\"']+([^\s\"']{6,})",
    # Kreditkartennummern (Luhn-ähnlich, 13–19 Ziffern)
    "credit_card": r"\b(?:\d[\s\-]?){13,19}\b",
}


class PiiResult(NamedTuple):
    findings: list[PrivacyFinding]
    has_pii: bool
    categories: list[str]


def _load_yaml_patterns() -> dict[str, str]:
    if not _CONFIG_PATH.exists():
        return {}
    loaded = yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8")) or {}
    return loaded.get("patterns", {})


def detect_pii(text: str) -> list[PrivacyFinding]:
    """Rückwärtskompatibel: gibt einfache Liste zurück."""
    return detect_pii_full(text).findings


def detect_pii_full(text: str) -> PiiResult:
    """Gibt Findings + has_pii + Kategorien zurück."""
    findings: list[PrivacyFinding] = []
    categories: set[str] = set()

    # Built-in patterns
    for name, pattern in _BUILTIN_PATTERNS.items():
        for match in re.findall(pattern, text, re.IGNORECASE):
            hit = match if isinstance(match, str) else match[0]
            findings.append(PrivacyFinding(pattern_name=name, match=hit))
            categories.add(name)

    # Externe YAML-Patterns (z.B. projektspezifisch)
    for name, pattern in _load_yaml_patterns().items():
        for match in re.findall(pattern, text):
            findings.append(PrivacyFinding(pattern_name=name, match=match))
            categories.add(name)

    return PiiResult(
        findings=findings,
        has_pii=len(findings) > 0,
        categories=sorted(categories),
    )
