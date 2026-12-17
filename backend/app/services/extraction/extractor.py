"""Invoice-level LLM extraction: one invoice unit (with page refs) per call, never a whole document.

Flow: build delimited data block -> cache lookup -> provider call (strict JSON schema) -> Pydantic
validation -> at most one repair retry on malformed output -> normalise -> ground against source text.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from pydantic import ValidationError

from app.core.config import Settings
from app.prompts.invoice_extraction import (
    EXTRACTION_PROMPT_VERSION,
    EXTRACTION_SYSTEM_PROMPT,
    extraction_user_message,
)
from app.services.extraction.boundaries import InvoiceUnit
from app.services.extraction.cache import LlmCache, cache_key
from app.services.extraction.grounding import ground
from app.services.extraction.llm import LlmError, LlmOutputError, LlmProvider, LlmUsage
from app.services.extraction.normalize import normalize_currency, parse_date, parse_plain_decimal
from app.services.extraction.schemas import (
    HEADER_FIELDS,
    INVOICE_JSON_SCHEMA,
    Evidence,
    ExtractedInvoice,
    LineItem,
    LlmInvoice,
)

log = logging.getLogger(__name__)
TRUNCATION_MARKER = "\n[... text truncated ...]\n"


@dataclass(slots=True)
class ExtractionResult:
    invoice: ExtractedInvoice
    raw: dict  # the validated model output, stored in invoices.raw_extraction
    model: str
    prompt_version: str = EXTRACTION_PROMPT_VERSION
    cached: bool = False
    truncated: bool = False
    repaired: bool = False
    review_reasons: list[str] = field(default_factory=list)


def fit_pages(pages: list[tuple[int, str]], max_chars: int) -> tuple[list[tuple[int, str]], bool]:
    """Cap the text sent for one invoice. Each page keeps its head (header, line items) and tail (totals)."""
    total = sum(len(t) for _, t in pages)
    if total <= max_chars:
        return pages, False
    budget = max(max_chars // max(len(pages), 1), 200)
    head = int(budget * 0.6)
    tail = budget - head
    out = []
    for number, text in pages:
        if len(text) > budget:
            text = text[:head] + TRUNCATION_MARKER + text[-tail:]
        out.append((number, text))
    return out, True


def to_extracted(llm: LlmInvoice, unit_pages: list[int]) -> ExtractedInvoice:
    inv = ExtractedInvoice(page_start=unit_pages[0], page_end=unit_pages[-1], extraction_method="llm")
    inv.uncertain_fields.update(llm.uncertain_fields)
    inv.invoice_number = (llm.invoice_number or "").strip() or None
    inv.supplier_name = (llm.supplier_name or "").strip() or None
    inv.customer_name = (llm.customer_name or "").strip() or None
    inv.invoice_date_raw = (llm.invoice_date_raw or "").strip() or None

    for name in ("subtotal", "tax", "total", "currency"):
        raw = getattr(llm, name)
        if raw is not None and str(raw).strip():
            inv.raw_values[name] = str(raw).strip()[:64]
    if inv.invoice_date_raw:
        inv.raw_values["invoice_date"] = inv.invoice_date_raw[:64]
    for name in ("subtotal", "tax", "total"):
        value, uncertain = parse_plain_decimal(getattr(llm, name))
        if uncertain:
            inv.uncertain_fields.add(name)
        setattr(inv, name, value)

    if llm.currency is not None:
        inv.currency = normalize_currency(llm.currency)
        if inv.currency is None:
            inv.uncertain_fields.add("currency")

    # Re-derive the date from the printed text where possible; never trust the model's reading of 03/04.
    # The model's ISO date is used only when the printed text is a format parse_date does not know
    # (an ambiguous numeric date, including a two-digit year, is never taken from the model).
    parsed, ambiguous = parse_date(inv.invoice_date_raw) if inv.invoice_date_raw else (None, False)
    if parsed is None and not ambiguous and llm.invoice_date:
        parsed, ambiguous = parse_date(llm.invoice_date)
    inv.invoice_date, inv.date_ambiguous = parsed, ambiguous
    if ambiguous or (inv.invoice_date_raw and parsed is None):
        inv.uncertain_fields.add("invoice_date")

    valid_pages = set(unit_pages)
    for item in llm.line_items:
        numbers = {k: parse_plain_decimal(getattr(item, k)) for k in ("quantity", "unit_price", "amount")}
        if any(uncertain for _, uncertain in numbers.values()):
            inv.uncertain_fields.add("line_items")
        inv.line_items.append(
            LineItem(
                description=(item.description or "").strip() or None,
                quantity=numbers["quantity"][0],
                unit_price=numbers["unit_price"][0],
                amount=numbers["amount"][0],
                source_page=item.page if item.page in valid_pages else None,
            )
        )
    for ev in llm.evidence:
        if ev.field not in inv.evidence and getattr(inv, ev.field, None) is not None:
            inv.evidence[ev.field] = Evidence(page=ev.page if ev.page in valid_pages else None, snippet=ev.snippet)
    return inv


class InvoiceExtractor:
    def __init__(self, provider: LlmProvider, cache: LlmCache, settings: Settings) -> None:
        self._provider = provider
        self._cache = cache
        self._settings = settings

    def _call(self, messages: list[dict[str, str]], usage: LlmUsage) -> str:
        return self._provider.complete_json(
            messages=messages, schema=INVOICE_JSON_SCHEMA, schema_name="invoice", usage=usage
        )

    def _parse(self, content: str) -> LlmInvoice:
        return LlmInvoice.model_validate_json(content)

    def extract(self, unit: InvoiceUnit, page_text: dict[int, str], usage: LlmUsage) -> ExtractionResult:
        pages = [(p, page_text.get(p, "")) for p in unit.pages]
        sent, truncated = fit_pages(pages, self._settings.llm_max_input_chars)
        messages = [
            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": extraction_user_message(sent)},
        ]
        key = cache_key(
            prompt_version=EXTRACTION_PROMPT_VERSION,
            model=self._provider.model,
            schema=INVOICE_JSON_SCHEMA,
            messages=messages,
            variant=getattr(self._provider, "cache_variant", ""),
        )
        cached = self._cache.get(key)
        parsed: LlmInvoice | None = None
        repaired = from_cache = False
        if cached is not None:
            try:
                parsed = self._parse(cached)
                usage.cache_hits += 1
                from_cache = True
            except ValidationError:
                parsed = None  # stale or corrupt entry: ignore it

        if parsed is None:
            content: str | None = None
            try:
                content = self._call(messages, usage)
                parsed = self._parse(content)
            except (LlmOutputError, ValidationError) as first_error:
                # One repair retry. Only the schema errors are sent back, not new document text.
                usage.repairs += 1
                repaired = True
                detail = (
                    "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in first_error.errors()[:10])
                    if isinstance(first_error, ValidationError)
                    else "the output did not match the schema"
                )
                repair = list(messages)
                if content:
                    repair.append({"role": "assistant", "content": content[:4000]})
                repair.append(
                    {
                        "role": "user",
                        "content": f"Your previous answer was invalid ({detail}). "
                        "Return corrected JSON only, matching the schema.",
                    }
                )
                try:
                    content = self._call(repair, usage)
                    parsed = self._parse(content)
                except ValidationError as exc:
                    raise LlmError("LLM_BAD_OUTPUT", "Model output failed validation after one repair retry") from exc
            if content is None:  # unreachable: every path above sets it or raises
                raise LlmError("LLM_BAD_OUTPUT", "Model returned no content")
            self._cache.set(key, content, self._settings.llm_cache_ttl_seconds)

        invoice = ground(to_extracted(parsed, unit.pages), dict(pages))
        reasons = []
        if truncated:
            reasons.append("input truncated to LLM_MAX_INPUT_CHARS")
        if unit.ambiguous:
            reasons.append("invoice boundaries were ambiguous")
        elif unit.resolved_by == "llm":
            reasons.append("invoice boundaries were decided by the LLM fallback")
        if invoice.ungrounded_fields:
            reasons.append("values not found in source text: " + ", ".join(sorted(invoice.ungrounded_fields)))
        uncertain = sorted(f for f in invoice.uncertain_fields if f in HEADER_FIELDS or f == "line_items")
        if uncertain:
            reasons.append("uncertain fields: " + ", ".join(uncertain))
        log.info(
            "invoice extracted",
            extra={"pages": f"{unit.page_start}-{unit.page_end}", "cached": from_cache, "repaired": repaired},
        )
        return ExtractionResult(
            invoice=invoice,
            raw=json.loads(parsed.model_dump_json()),
            model=self._provider.model,
            cached=from_cache,
            truncated=truncated,
            repaired=repaired,
            review_reasons=reasons,
        )
