"""Document-level extraction: spreadsheets via column mapping (LLM only if mapping fails), PDFs and images via
deterministic boundary detection then one LLM call per invoice unit. A failed unit never fails the others.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field

from app.core.config import Settings
from app.services.document_processing.spreadsheet import SheetTable, render_table_text
from app.services.extraction.boundaries import InvoiceUnit, detect_boundaries, resolve_ambiguous
from app.services.extraction.cache import LlmCache
from app.services.extraction.column_mapping import map_sheet
from app.services.extraction.extractor import InvoiceExtractor
from app.services.extraction.llm import LlmError, LlmProvider, LlmUsage
from app.services.extraction.schemas import ExtractedInvoice

log = logging.getLogger(__name__)


@dataclass(slots=True)
class UnitOutcome:
    invoice: ExtractedInvoice | None
    raw: dict | None = None
    model: str | None = None
    prompt_version: str | None = None
    review_reasons: list[str] = field(default_factory=list)
    error_code: str | None = None
    unit: InvoiceUnit | None = None


@dataclass(slots=True)
class DocumentExtraction:
    outcomes: list[UnitOutcome] = field(default_factory=list)
    units: list[InvoiceUnit] = field(default_factory=list)
    usage: LlmUsage = field(default_factory=LlmUsage)

    @property
    def failed_units(self) -> int:
        return sum(o.error_code is not None for o in self.outcomes)


def _llm_unit(
    extractor: InvoiceExtractor | None, unit: InvoiceUnit, text: dict[int, str], usage: LlmUsage
) -> UnitOutcome:
    if extractor is None:
        return UnitOutcome(
            invoice=None,
            error_code="LLM_NOT_CONFIGURED",
            unit=unit,
            review_reasons=["LLM extraction needed but no provider is configured"],
        )
    try:
        res = extractor.extract(unit, text, usage)
    except LlmError as exc:
        log.warning("invoice unit failed", extra={"pages": unit.pages, "error_code": exc.code})
        return UnitOutcome(invoice=None, error_code=exc.code, unit=unit)
    return UnitOutcome(
        invoice=res.invoice,
        raw=res.raw,
        model=res.model,
        prompt_version=res.prompt_version,
        review_reasons=res.review_reasons,
        unit=unit,
    )


def extract_from_pages(
    pages: list[tuple[int, str]],
    provider: LlmProvider | None,
    cache: LlmCache,
    settings: Settings,
    usage: LlmUsage | None = None,
    on_unit: Callable[[int, int], None] | None = None,
) -> DocumentExtraction:
    """`on_unit(done, total)` runs after each unit (the pipeline commits a heartbeat there)."""
    out = DocumentExtraction(usage=usage or LlmUsage())
    text = {n: t for n, t in pages}
    units = detect_boundaries([(n, t) for n, t in pages])
    units = resolve_ambiguous(units, text, provider, cache, out.usage, settings.llm_cache_ttl_seconds)
    out.units = units
    extractor = InvoiceExtractor(provider, cache, settings) if provider else None
    for i, unit in enumerate(units, 1):
        if not any(text.get(p, "").strip() for p in unit.pages):
            continue  # blank pages only: nothing to extract
        out.outcomes.append(_llm_unit(extractor, unit, text, out.usage))
        if on_unit:
            on_unit(i, len(units))
    return out


def extract_from_tables(
    tables: list[tuple[int, SheetTable]],
    provider: LlmProvider | None,
    cache: LlmCache,
    settings: Settings,
    usage: LlmUsage | None = None,
    on_unit: Callable[[int, int], None] | None = None,
) -> DocumentExtraction:
    """`tables` holds (page_number, sheet) pairs; page_number is the sheet's document_pages number."""
    out = DocumentExtraction(usage=usage or LlmUsage())
    extractor = InvoiceExtractor(provider, cache, settings) if provider else None
    for sheet_index, (page_number, table) in enumerate(tables, 1):
        mapping = map_sheet(table)
        formulas = table.details.get("formulas_without_values")
        formula_reason = (
            f"{formulas} formula cell(s) in sheet '{table.name}' have no saved value and read as empty; "
            "open and save the file in Excel, then reprocess"
            if formulas
            else None
        )
        if mapping.mapped:
            for i, inv in enumerate(mapping.invoices):
                reasons = []
                if i in mapping.repeated_from_row:
                    reasons.append(
                        f"invoice number already appears on row {mapping.repeated_from_row[i]} of sheet '{table.name}'"
                    )
                if inv.uncertain_fields:
                    reasons.append("uncertain fields: " + ", ".join(sorted(inv.uncertain_fields)))
                if formula_reason:
                    reasons.append(formula_reason)
                out.outcomes.append(UnitOutcome(invoice=inv, review_reasons=reasons))
            continue
        if not table.rows:
            continue
        unit = InvoiceUnit(pages=[page_number], ambiguous=True, reasons=[f"column mapping failed: {mapping.reason}"])
        outcome = _llm_unit(extractor, unit, {page_number: render_table_text(table)}, out.usage)
        if outcome.invoice is not None:
            outcome.invoice.sheet_name = table.name
            outcome.invoice.page_start = outcome.invoice.page_end = None
            outcome.review_reasons.append("spreadsheet extracted by LLM fallback (column mapping failed)")
            if formula_reason:
                outcome.review_reasons.append(formula_reason)
        out.outcomes.append(outcome)
        if on_unit:
            on_unit(sheet_index, len(tables))  # only after an LLM fallback; mapped sheets take no time
    return out
