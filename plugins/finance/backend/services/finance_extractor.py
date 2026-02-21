from __future__ import annotations

import re
from hashlib import sha256

from app.models.document import FinanceData

_AMOUNT_RE = re.compile(r"(?P<amount>\d{1,4}(?:[.,]\d{2})?)\s?(?:EUR|€)", re.IGNORECASE)
_IBAN_RE = re.compile(r"\b([A-Z]{2}\d{2}[A-Z0-9]{10,30})\b")
_SENDER_RE = re.compile(r"\b(REWE|LIDL|ALDI|NETTO|EDEKA|AMAZON|SPARKASSE|VOLKSBANK|FINANZAMT)\b", re.IGNORECASE)


def _mask_iban(iban: str) -> str:
    compact = iban.replace(" ", "")
    if len(compact) < 8:
        return compact
    return f"{compact[:4]}***{compact[-4:]}"


def _pseudo_encrypt(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def extract_financial_data(text: str) -> FinanceData:
    amount_match = _AMOUNT_RE.search(text)
    iban_match = _IBAN_RE.search(text.upper())
    sender_match = _SENDER_RE.search(text)

    amount = None
    if amount_match:
        amount_raw = amount_match.group("amount").replace(",", ".")
        try:
            amount = float(amount_raw)
        except ValueError:
            amount = None

    iban = iban_match.group(1) if iban_match else None
    return FinanceData(
        sender=sender_match.group(1).upper() if sender_match else None,
        amount_eur=amount,
        iban=_pseudo_encrypt(iban) if iban else None,
        iban_masked=_mask_iban(iban) if iban else None,
        extracted=bool(amount_match or iban_match or sender_match),
    )

