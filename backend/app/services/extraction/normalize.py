"""Deterministic parsing and normalisation shared by LLM extraction, column mapping and grounding."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_CURRENCY_NOISE = re.compile(r"[^\d,.\-()]")
_THOUSANDS_DOT = re.compile(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$")  # 1.234,56
_THOUSANDS_COMMA = re.compile(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$")  # 1,234.56
_PLAIN = re.compile(r"^-?\d+([.,]\d+)?$")
_NUMBER_TOKEN = re.compile(r"\(?-?\d[\d.,]*\d\)?|\d")
# "1 234.50" / "1'234.50": a single space or apostrophe between groups of exactly three digits.
_GROUPED_TOKEN = re.compile(r"(?<![\d.,])\d{1,3}(?:[ '\u202f]\d{3})+(?:[.,]\d{1,4})?(?![\d])")

ISO_CURRENCY = re.compile(r"^[A-Z]{3}$")
# Symbols that map to exactly one currency. "$" and "¥" are ambiguous and map to nothing.
UNAMBIGUOUS_SYMBOLS = {"€": "EUR", "£": "GBP", "₹": "INR", "৳": "BDT", "₩": "KRW", "₦": "NGN", "₱": "PHP"}


def parse_decimal(value: object) -> Decimal | None:
    """Parse a printed amount ("1,234.50", "1.234,50", "$ 99", "(12.00)") into Decimal, or None if unclear."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))
    s = str(value).strip()
    if not s:
        return None
    negative = s.startswith("(") and s.endswith(")")
    s = _CURRENCY_NOISE.sub("", s).strip("()")
    if s.startswith("-"):
        negative, s = True, s[1:]
    if not s:
        return None
    if _THOUSANDS_COMMA.match(s):
        s = s.replace(",", "")
    elif _THOUSANDS_DOT.match(s):
        s = s.replace(".", "").replace(",", ".")
    elif _PLAIN.match(s):
        s = s.replace(",", ".")
    else:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return -d if negative else d


def numbers_in_text(text: str) -> set[Decimal]:
    """Every amount printed in the text, under both decimal-separator conventions."""
    found: set[Decimal] = set()
    for grouped in _GROUPED_TOKEN.findall(text):
        d = parse_decimal(re.sub(r"[ '\u202f]", "", grouped))
        if d is not None:
            found.add(d)
    for token in _NUMBER_TOKEN.findall(text):
        for candidate in {token, token.strip("()")}:
            d = parse_decimal(candidate)
            if d is not None:
                found.add(abs(d))
        # "1,5" may be 1.5 or 15; "1.234" may be 1.234 or 1234. Keep both readings for grounding.
        if re.fullmatch(r"\d+,\d{1,2}", token):
            found.add(Decimal(token.replace(",", ".")))
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", token):
            found.add(Decimal(token.replace(".", "")))
    return found


_DATE_FORMATS_UNAMBIGUOUS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%B %d %Y",
    "%b %d %Y",
    "%d-%b-%Y",
    "%d-%B-%Y",
)
_NUMERIC_DMY = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$")


def parse_date(value: object) -> tuple[date | None, bool]:
    """Return (date, ambiguous). Numeric dates like 03/04/2026 where day and month could swap are ambiguous."""
    if value is None:
        return None, False
    if isinstance(value, datetime):
        return value.date(), False
    if isinstance(value, date):
        return value, False
    s = " ".join(str(value).replace(",", ", ").split()).replace(" ,", ",")
    s = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", s)
    if not s:
        return None, False
    for fmt in _DATE_FORMATS_UNAMBIGUOUS:
        try:
            return datetime.strptime(s, fmt).date(), False
        except ValueError:
            continue
    if s[:10] != s and len(s) > 10:  # ISO datetime "2026-01-15T00:00:00"
        try:
            return datetime.fromisoformat(s).date(), False
        except ValueError:
            pass
    m = _NUMERIC_DMY.match(s)
    if m:
        a, b, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        options = set()
        for day, month in ((a, b), (b, a)):
            try:
                options.add(date(year, month, day))
            except ValueError:
                pass
        if len(options) == 1:
            return options.pop(), False
        if len(options) > 1:
            return None, True
    return None, False


def collapse_ws(text: str) -> str:
    return " ".join(text.split())


def normalize_invoice_number(value: str | None) -> str | None:
    """Uppercase alphanumerics only: 'inv-001', 'INV 001' and 'INV001' compare equal."""
    if not value:
        return None
    out = re.sub(r"[^0-9A-Za-z]", "", unicodedata.normalize("NFKC", value)).upper()
    return out or None


_LEGAL_SUFFIXES = re.compile(
    r"\b(ltd|limited|llc|inc|incorporated|corp|corporation|co|gmbh|plc|pvt|private|sa|bv|ag)\b\.?"
)


def normalize_name(value: str | None) -> str | None:
    """Lowercase, punctuation and legal suffixes removed: 'ACME Supplies Ltd.' -> 'acme supplies'."""
    if not value:
        return None
    s = unicodedata.normalize("NFKC", value).lower().replace("&", " and ")
    s = re.sub(r"[^\w\s]", " ", s)
    s = _LEGAL_SUFFIXES.sub(" ", s)
    s = collapse_ws(s)
    return s or None


def normalize_currency(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    if v in UNAMBIGUOUS_SYMBOLS:
        return UNAMBIGUOUS_SYMBOLS[v]
    v = v.upper()
    return v if ISO_CURRENCY.match(v) else None
