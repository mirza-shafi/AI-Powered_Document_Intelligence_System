"""Deterministic hallucination guard: a value the model returns must be visible in the source text.

Anything that cannot be found is set to None and listed in `ungrounded_fields`, so the invoice goes to
review instead of carrying an invented value. Evidence snippets that are not in the cited page are dropped.
"""

from __future__ import annotations

import re

from rapidfuzz import fuzz

from app.services.extraction.normalize import UNAMBIGUOUS_SYMBOLS, collapse_ws, numbers_in_text
from app.services.extraction.schemas import ExtractedInvoice

NAME_MIN_SIMILARITY = 90  # rapidfuzz partial_ratio; tolerates OCR noise like "Acrne" for "Acme"


def _alnum(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", text.lower())


def _name_in_text(name: str, text_lower: str) -> bool:
    needle = collapse_ws(name.lower())
    if needle in text_lower:
        return True
    return len(needle) >= 4 and fuzz.partial_ratio(needle, text_lower) >= NAME_MIN_SIMILARITY


def _currency_in_text(code: str, text: str) -> bool:
    if re.search(rf"\b{re.escape(code)}\b", text, re.IGNORECASE):
        return True
    return any(sym in text and cur == code for sym, cur in UNAMBIGUOUS_SYMBOLS.items())


def ground(invoice: ExtractedInvoice, pages: dict[int, str]) -> ExtractedInvoice:
    full = "\n".join(pages.values())
    text_lower = collapse_ws(full.lower())
    text_alnum = _alnum(full)
    numbers = numbers_in_text(full)

    def drop(field: str) -> None:
        setattr(invoice, field, None)
        invoice.ungrounded_fields.add(field)
        invoice.evidence.pop(field, None)

    if invoice.invoice_number and _alnum(invoice.invoice_number) not in text_alnum:
        drop("invoice_number")
    for field in ("supplier_name", "customer_name"):
        value = getattr(invoice, field)
        if value and not _name_in_text(value, text_lower):
            drop(field)
    for field in ("subtotal", "tax", "total"):
        value = getattr(invoice, field)
        if value is not None and abs(value) not in numbers:
            drop(field)
    if invoice.currency and not _currency_in_text(invoice.currency, full):
        drop("currency")
    if invoice.invoice_date_raw and collapse_ws(invoice.invoice_date_raw.lower()) not in text_lower:
        invoice.invoice_date_raw = None
        drop("invoice_date")
    elif invoice.invoice_date is not None and not invoice.invoice_date_raw:
        iso = invoice.invoice_date.isoformat()
        if iso not in full:
            drop("invoice_date")

    for item in invoice.line_items:
        for field in ("quantity", "unit_price", "amount"):
            value = getattr(item, field)
            if value is not None and abs(value) not in numbers:
                setattr(item, field, None)
                invoice.ungrounded_fields.add(f"line_items.{field}")

    for field, ev in list(invoice.evidence.items()):
        page_text = collapse_ws(pages.get(ev.page, full).lower()) if ev.page else text_lower
        if collapse_ws(ev.snippet.lower()) not in page_text:
            del invoice.evidence[field]
    return invoice
