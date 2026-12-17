"""Deterministic invoice boundary detection. Runs before any LLM call.

Splits a document's pages into invoice units using, in priority order:
  1. "Page x of y" markers: x == 1 starts an invoice, x > 1 continues one.
  2. Invoice numbers: a different number than the current unit's starts a new invoice; the same one continues.
  3. An "Invoice" / "Tax Invoice" heading after the current unit already showed a total line starts a new invoice.
  4. A different supplier header (first text line) on a page with its own total line, after the current
     unit already showed a total, starts a new invoice.
  5. Pages with no signal continue the current unit.
A unit is flagged ambiguous when it was split or joined on weak evidence (no invoice number, heading-only or
supplier-only change, a continuation page after a total line without "Page x of y"). Only ambiguous groups
are offered to the LLM fallback, and only page heads/tails are sent.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

from app.prompts.invoice_extraction import (
    BOUNDARY_JSON_SCHEMA,
    BOUNDARY_PROMPT_VERSION,
    BOUNDARY_SYSTEM_PROMPT,
    boundary_user_message,
)
from app.services.extraction.cache import LlmCache, cache_key
from app.services.extraction.llm import LlmError, LlmProvider, LlmUsage
from app.services.extraction.normalize import normalize_invoice_number

log = logging.getLogger(__name__)

_PAGE_X_OF_Y = re.compile(r"\bpage\s+(\d{1,4})\s*(?:of|/)\s*(\d{1,4})\b", re.IGNORECASE)
_INVOICE_NUMBER = re.compile(
    r"\b(?:invoice|inv|bill)\s*(?:no\.?|number|num\.?|#|id)?\s*[:#.]?\s*"
    r"([A-Z0-9][A-Z0-9\-/_.]{2,30}[A-Z0-9])\b",
    re.IGNORECASE,
)
_HEADING = re.compile(r"^\s*(?:tax\s+|commercial\s+|proforma\s+|pro-forma\s+)?invoice\b", re.IGNORECASE)
_TOTAL_LINE = re.compile(
    r"^\s*(?:grand\s+total|total\s+(?:amount\s+)?due|amount\s+due|balance\s+due|invoice\s+total|total)\b",
    re.IGNORECASE | re.MULTILINE,
)
_NUMBER_STOPWORDS = {"DATE", "NUMBER", "TOTAL", "TO", "FROM", "AMOUNT", "DUE", "NO", "INVOICE"}
HEAD_LINES = 15
LLM_SNIPPET_CHARS = 600
LLM_MAX_GROUP_PAGES = 12


@dataclass(slots=True)
class PageSignals:
    page: int
    blank: bool
    page_x: int | None = None
    page_y: int | None = None
    invoice_number: str | None = None
    heading: bool = False
    total_line: bool = False
    supplier_header: str | None = None


@dataclass(slots=True)
class InvoiceUnit:
    pages: list[int]
    invoice_number: str | None = None
    ambiguous: bool = False
    reasons: list[str] = field(default_factory=list)
    resolved_by: str = "rules"  # rules | llm

    @property
    def page_start(self) -> int:
        return self.pages[0]

    @property
    def page_end(self) -> int:
        return self.pages[-1]


def _find_invoice_number(text: str) -> str | None:
    # Manual scan instead of finditer: a rejected candidate such as the word "Invoice" in
    # "TAX INVOICE\nInvoice Number: X" must not swallow the keyword that follows it.
    pos = 0
    while match := _INVOICE_NUMBER.search(text, pos):
        candidate = match.group(1)
        if candidate.upper() not in _NUMBER_STOPWORDS and any(ch.isdigit() for ch in candidate):
            return normalize_invoice_number(candidate)
        pos = match.start(1)
    return None


def page_signals(page: int, text: str) -> PageSignals:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return PageSignals(page=page, blank=True)
    head = "\n".join(lines[:HEAD_LINES])
    sig = PageSignals(page=page, blank=False)
    m = _PAGE_X_OF_Y.search(text)
    if m:
        x, y = int(m.group(1)), int(m.group(2))
        if 1 <= x <= y:
            sig.page_x, sig.page_y = x, y
    sig.invoice_number = _find_invoice_number(head) or _find_invoice_number(text)
    sig.heading = any(_HEADING.match(ln) for ln in lines[:HEAD_LINES])
    sig.total_line = bool(_TOTAL_LINE.search(text))
    first = lines[0]
    if not _HEADING.match(first) and not _PAGE_X_OF_Y.search(first):
        sig.supplier_header = " ".join(first.lower().split())[:80]
    return sig


def detect_boundaries(pages: list[tuple[int, str]]) -> list[InvoiceUnit]:
    units: list[InvoiceUnit] = []
    current: InvoiceUnit | None = None
    cur_total = False
    cur_supplier: str | None = None

    def start(sig: PageSignals, reason: str, ambiguous: bool = False) -> None:
        nonlocal current, cur_total, cur_supplier
        current = InvoiceUnit(
            pages=[sig.page], invoice_number=sig.invoice_number, ambiguous=ambiguous, reasons=[reason]
        )
        units.append(current)
        cur_total, cur_supplier = sig.total_line, sig.supplier_header

    def extend(sig: PageSignals, reason: str | None = None, ambiguous: bool = False) -> None:
        nonlocal cur_total, cur_supplier
        assert current is not None
        current.pages.append(sig.page)
        current.invoice_number = current.invoice_number or sig.invoice_number
        current.ambiguous = current.ambiguous or ambiguous
        if reason:
            current.reasons.append(reason)
        cur_total = cur_total or sig.total_line
        cur_supplier = cur_supplier or sig.supplier_header

    for number, text in pages:
        sig = page_signals(number, text)
        if current is None:
            start(sig, "first page", ambiguous=sig.blank)
            continue
        if sig.blank:
            extend(sig, f"p{number}: blank page attached")
            continue
        num_changed = bool(
            sig.invoice_number and current.invoice_number and sig.invoice_number != current.invoice_number
        )
        num_same = bool(sig.invoice_number and sig.invoice_number == current.invoice_number)

        if sig.page_x == 1:
            start(sig, f"p{number}: 'Page 1 of {sig.page_y}'")
        elif sig.page_x and sig.page_x > 1:
            if num_changed:
                start(sig, f"p{number}: continuation marker but new invoice number", ambiguous=True)
            else:
                extend(sig)
        elif num_changed:
            start(sig, f"p{number}: new invoice number")
        elif num_same:
            extend(sig)
        elif sig.heading and cur_total:
            start(sig, f"p{number}: invoice heading after a total line", ambiguous=sig.invoice_number is None)
        elif sig.invoice_number and current.invoice_number is None and cur_total:
            start(sig, f"p{number}: invoice number after a total line")
        elif (
            cur_total
            and sig.total_line
            and sig.supplier_header
            and cur_supplier
            and sig.supplier_header != cur_supplier
        ):
            start(sig, f"p{number}: supplier header changed after a total line", ambiguous=True)
        elif cur_total:
            extend(sig, f"p{number}: continuation after a total line without page marker", ambiguous=True)
        else:
            extend(sig)

    for unit in units:
        if unit.invoice_number is None:
            unit.ambiguous = True
            unit.reasons.append("no invoice number found")
    return units


def _head_tail(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return text[:half] + "\n[...]\n" + text[-half:]


def resolve_ambiguous(
    units: list[InvoiceUnit],
    page_text: dict[int, str],
    provider: LlmProvider | None,
    cache: LlmCache,
    usage: LlmUsage,
    cache_ttl: int,
) -> list[InvoiceUnit]:
    """Ask the LLM to split ambiguous multi-page groups. Single-page units are never sent.

    Adjacent ambiguous units are merged into one group first, so a wrong split can be undone too.
    The answer is accepted only if it names pages from the group and starts with the group's first page;
    otherwise the deterministic split stands.
    """
    if provider is None:
        return units
    out: list[InvoiceUnit] = []
    i = 0
    while i < len(units):
        if not units[i].ambiguous:
            out.append(units[i])
            i += 1
            continue
        j = i
        group_pages: list[int] = []
        while j < len(units) and units[j].ambiguous and len(group_pages) + len(units[j].pages) <= LLM_MAX_GROUP_PAGES:
            group_pages += units[j].pages
            j += 1
        if j == i:  # a single unit larger than the cap: keep the rule-based result
            out.append(units[i])
            i += 1
            continue
        if len(group_pages) < 2:
            out.extend(units[i:j])
            i = j
            continue
        payload = [(p, _head_tail(page_text.get(p, ""), LLM_SNIPPET_CHARS)) for p in group_pages]
        messages = [
            {"role": "system", "content": BOUNDARY_SYSTEM_PROMPT},
            {"role": "user", "content": boundary_user_message(payload)},
        ]
        key = cache_key(
            prompt_version=BOUNDARY_PROMPT_VERSION,
            model=provider.model,
            schema=BOUNDARY_JSON_SCHEMA,
            messages=messages,
            variant=getattr(provider, "cache_variant", ""),
        )
        starts: list[int] | None = None
        try:
            raw = cache.get(key)
            if raw is not None:
                usage.cache_hits += 1
            else:
                raw = provider.complete_json(
                    messages=messages, schema=BOUNDARY_JSON_SCHEMA, schema_name="invoice_boundaries", usage=usage
                )
            parsed = json.loads(raw)
            candidate = sorted({int(p) for p in parsed.get("invoice_start_pages", [])})
            if candidate and candidate[0] == group_pages[0] and set(candidate) <= set(group_pages):
                starts = candidate
                cache.set(key, raw, cache_ttl)
        except (LlmError, ValueError, TypeError, AttributeError) as exc:
            log.warning("boundary llm fallback failed; keeping rule-based split", extra={"error": type(exc).__name__})
        if starts is None:
            out.extend(units[i:j])
        else:
            start_set = set(starts)
            for p in group_pages:
                if p in start_set:
                    out.append(
                        InvoiceUnit(pages=[p], ambiguous=False, reasons=["llm boundary fallback"], resolved_by="llm")
                    )
                else:
                    out[-1].pages.append(p)
            for unit in out[-len(starts) :]:
                unit.invoice_number = next(
                    (
                        s.invoice_number
                        for s in (page_signals(p, page_text.get(p, "")) for p in unit.pages)
                        if s.invoice_number
                    ),
                    None,
                )
        i = j
    return out
