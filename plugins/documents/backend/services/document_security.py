"""Document Security – Verschlüsselung + Klassifizierung.

Fernet AES-128 + PBKDF2(master_key + doc_id) für CONFIDENTIAL-Dokumente.
Klassifizierung: PII-Fund → CONFIDENTIAL, sonst PUBLIC.
"""
import base64
import hashlib
import os
from typing import Literal

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from plugins.ocr_service.backend.services.pii_detector import detect_pii_full

Classification = Literal["PUBLIC", "CONFIDENTIAL"]

# Schlüsselwörter, die auch ohne PII zur CONFIDENTIAL-Einstufung führen
_CONFIDENTIAL_KEYWORDS = [
    "geheimhaltung", "vertraulich", "confidential", "secret",
    "passwort", "password", "zugangsdaten", "credentials",
    "verschlüsselt", "encrypted", "streng geheim",
]


class DocumentClassifier:
    """Klassifiziert Dokumente anhand von PII-Funden und Schlüsselwörtern."""

    @staticmethod
    def classify(text: str) -> tuple[Classification, list[str]]:
        """Gibt (Klassifizierung, Gründe) zurück."""
        reasons: list[str] = []

        # PII-Check
        result = detect_pii_full(text)
        if result.has_pii:
            reasons.extend([f"PII:{cat}" for cat in result.categories])

        # Keyword-Check
        lower = text.lower()
        for kw in _CONFIDENTIAL_KEYWORDS:
            if kw in lower:
                reasons.append(f"keyword:{kw}")

        classification: Classification = "CONFIDENTIAL" if reasons else "PUBLIC"
        return classification, reasons


class DocumentEncryption:
    """Fernet-Verschlüsselung mit dokumentspezifischem Schlüssel.

    Schlüssel = PBKDF2(master_key + doc_id) – damit ist jedes Dokument
    mit einem eindeutigen Schlüssel verschlüsselt.
    """

    def __init__(self) -> None:
        master_key = os.getenv("BOHUB_MASTER_ENCRYPTION_KEY", "")
        if not master_key:
            raise EnvironmentError(
                "BOHUB_MASTER_ENCRYPTION_KEY nicht gesetzt. "
                "Bitte in .env oder Docker-Secret konfigurieren."
            )
        self._master_key = master_key.encode()

    def _derive_key(self, doc_id: str) -> bytes:
        """Leitet einen Fernet-Schlüssel aus master_key + doc_id ab."""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=hashlib.sha256(doc_id.encode()).digest(),
            iterations=100_000,
        )
        raw = kdf.derive(self._master_key)
        return base64.urlsafe_b64encode(raw)

    def encrypt(self, doc_id: str, plaintext: bytes) -> bytes:
        """Verschlüsselt Inhalt mit dokumentspezifischem Schlüssel."""
        key = self._derive_key(doc_id)
        f = Fernet(key)
        return f.encrypt(plaintext)

    def decrypt(self, doc_id: str, ciphertext: bytes) -> bytes:
        """Entschlüsselt Inhalt mit dokumentspezifischem Schlüssel."""
        key = self._derive_key(doc_id)
        f = Fernet(key)
        return f.decrypt(ciphertext)


def classify_and_encrypt(
    doc_id: str,
    text: str,
    raw_file: bytes,
    encryption: DocumentEncryption,
) -> dict:
    """Klassifiziert + verschlüsselt falls CONFIDENTIAL.

    Returns dict mit classification, reasons, encrypted (bool), content (bytes).
    """
    classification, reasons = DocumentClassifier.classify(text)

    if classification == "CONFIDENTIAL":
        content = encryption.encrypt(doc_id, raw_file)
        encrypted = True
    else:
        content = raw_file
        encrypted = False

    return {
        "classification": classification,
        "reasons": reasons,
        "encrypted": encrypted,
        "content": content,
    }
