"""Deterministic spreadsheet extraction: map header synonyms to invoice fields, group rows into invoices.

Supports both common layouts:
  - one row per invoice (header fields only): every row is its own invoice, and
  - one row per line item with the invoice fields repeated, or filled only on the first row of each invoice:
    consecutive rows with the same invoice number form one invoice.
An invoice number that appears again further down is a separate record (a possible duplicate).
Mapping succeeds only if an invoice-number column and a total or amount column are found. Otherwise the
caller falls back to the LLM for that sheet. Every invoice keeps its sheet name and row range.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app.services.document_processing.spreadsheet import SheetTable
from app.services.extraction.normalize import (
    normalize_currency,
    normalize_invoice_number,
    parse_amount,
    parse_date,
)
from app.services.extraction.schemas import Evidence, ExtractedInvoice, LineItem

SYNONYMS: dict[str, tuple[str, ...]] = {
    "invoice_number": (
        "invoice number",
        "invoice no",
        "invoice num",
        "invoice id",
        "invoice",
        "inv no",
        "inv number",
        "inv",
        "bill no",
        "bill number",
        "document number",
        "doc no",
        "reference",
        "ref no",
    ),
    "invoice_date": ("invoice date", "date", "inv date", "bill date", "issue date", "document date", "date issued"),
    "supplier_name": ("supplier", "supplier name", "vendor", "vendor name", "seller", "issuer", "from"),
    "customer_name": ("customer", "customer name", "client", "client name", "bill to", "buyer", "sold to"),
    "subtotal": ("subtotal", "sub total", "net", "net amount", "net total", "amount before tax", "total before tax"),
    "tax": ("tax", "vat", "gst", "tax amount", "vat amount", "sales tax"),
    "total": (
        "total",
        "invoice total",
        "grand total",
        "total amount",
        "amount due",
        "gross",
        "gross amount",
        "total due",
    ),
    "currency": ("currency", "ccy", "currency code", "cur"),
    "description": ("description", "item", "item description", "product", "details", "service", "line description"),
    "quantity": ("quantity", "qty", "units", "qnty"),
    "unit_price": ("unit price", "price", "rate", "unit cost", "price per unit"),
    "amount": ("amount", "line total", "line amount", "extended price", "ext price", "line value"),
}
HEADER_SCAN_ROWS = 20
LINE_COLUMNS = ("description", "quantity", "unit_price", "amount")
INVOICE_COLUMNS = ("invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency")


def _norm_header(value: str) -> str:
    s = value.lower().replace("#", " no ").replace("_", " ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\b(number|num|nbr)\b", "number", s)
    return " ".join(s.split())


_LOOKUP = {_norm_header(syn): fld for fld, syns in SYNONYMS.items() for syn in syns}


@dataclass(slots=True)
class MappingResult:
    sheet: str
    mapped: bool
    columns: dict[str, int] = field(default_factory=dict)  # field -> column index
    header_row: int | None = None
    invoices: list[ExtractedInvoice] = field(default_factory=list)
    skipped_rows: list[int] = field(default_factory=list)
    reason: str | None = None
    # Index into `invoices` -> first row where the same invoice number already appeared.
    repeated_from_row: dict[int, int] = field(default_factory=dict)


def map_header(cells: list[str]) -> dict[str, int]:
    columns: dict[str, int] = {}
    for index, cell in enumerate(cells):
        fld = _LOOKUP.get(_norm_header(cell)) if cell else None
        if fld and fld not in columns:
            columns[fld] = index
    return columns


def _find_header(table: SheetTable) -> tuple[int | None, dict[str, int]]:
    best: tuple[int | None, dict[str, int]] = (None, {})
    for row_number, cells in table.rows[:HEADER_SCAN_ROWS]:
        cols = map_header(cells)
        if len(cols) > len(best[1]):
            best = (row_number, cols)
    return best


def _cell(cells: list[str], columns: dict[str, int], name: str) -> str | None:
    idx = columns.get(name)
    if idx is None or idx >= len(cells):
        return None
    value = cells[idx].strip()
    return value or None


def _number(
    cells: list[str], columns: dict[str, int], name: str, numeric: set[tuple[int, int]], row: int
) -> tuple[Decimal | None, bool]:
    """(value, ambiguous). Cells stored as numbers are exact; text cells go through parse_amount."""
    raw = _cell(cells, columns, name)
    if raw is None:
        return None, False
    if (row, columns[name]) in numeric:
        try:
            return Decimal(raw), False
        except InvalidOperation:
            return None, True
    value, ambiguous = parse_amount(raw)
    return value, ambiguous or value is None  # a printed value that cannot be read is uncertain, not empty


def map_sheet(table: SheetTable) -> MappingResult:
    header_row, columns = _find_header(table)
    result = MappingResult(sheet=table.name, mapped=False, columns=columns, header_row=header_row)
    has_line_cols = any(c in columns for c in ("description", "quantity", "unit_price"))
    if "total" not in columns and "amount" in columns and not has_line_cols:
        columns["total"] = columns.pop("amount")  # one row per invoice: "Amount" is the invoice total
    if "invoice_number" not in columns or not ({"total", "amount"} & columns.keys()):
        result.reason = "no invoice-number column and total/amount column found"
        return result
    result.mapped = True

    # Only consecutive rows with the same number form one invoice (line-item layout). A number that
    # repeats further down is a separate record, so duplicate detection can see it.
    current: ExtractedInvoice | None = None
    current_key: str | None = None
    first_row: dict[str, int] = {}
    for row_number, cells in table.rows:
        if header_row is not None and row_number <= header_row:
            continue
        raw_number = _cell(cells, columns, "invoice_number")
        has_line = any(_cell(cells, columns, c) for c in LINE_COLUMNS if c in columns)
        if raw_number:
            key = normalize_invoice_number(raw_number) or raw_number
            continues = current is not None and key == current_key and has_line_cols
            inv = current if continues else None
            if inv is None:
                inv = ExtractedInvoice(
                    invoice_number=raw_number,
                    sheet_name=table.name,
                    row_start=row_number,
                    row_end=row_number,
                    extraction_method="column_mapping",
                )
                inv.evidence["invoice_number"] = Evidence(
                    page=None, snippet=raw_number, sheet=table.name, row=row_number
                )
                if key in first_row:
                    result.repeated_from_row[len(result.invoices)] = first_row[key]
                else:
                    first_row[key] = row_number
                result.invoices.append(inv)
            current, current_key = inv, key
        elif current is None or not has_line:
            result.skipped_rows.append(row_number)
            continue
        inv = current
        inv.row_end = max(inv.row_end or row_number, row_number)
        _fill_header_fields(inv, cells, columns, table.name, row_number, table.numeric)
        if has_line_cols and has_line:
            numbers = {
                k: _number(cells, columns, k, table.numeric, row_number)
                for k in ("quantity", "unit_price", "amount")
                if k in columns
            }
            if any(ambiguous for _, ambiguous in numbers.values()):
                inv.uncertain_fields.add("line_items")
            inv.line_items.append(
                LineItem(
                    description=_cell(cells, columns, "description"),
                    quantity=numbers.get("quantity", (None, False))[0],
                    unit_price=numbers.get("unit_price", (None, False))[0],
                    amount=numbers.get("amount", (None, False))[0],
                    source_sheet=table.name,
                    source_row=row_number,
                )
            )
    return result


def _fill_header_fields(
    inv: ExtractedInvoice,
    cells: list[str],
    columns: dict[str, int],
    sheet: str,
    row: int,
    numeric: set[tuple[int, int]],
) -> None:
    for name in INVOICE_COLUMNS:
        raw = _cell(cells, columns, name)
        if raw is None:
            continue
        if name in ("invoice_date", "subtotal", "tax", "total", "currency"):
            inv.raw_values.setdefault(name, raw[:64])
        if name == "invoice_date":
            value, ambiguous = parse_date(raw)
            if inv.invoice_date_raw is None:
                inv.invoice_date_raw, inv.invoice_date, inv.date_ambiguous = raw, value, ambiguous
                if ambiguous or value is None:
                    inv.uncertain_fields.add("invoice_date")
            elif value != inv.invoice_date:
                inv.uncertain_fields.add("invoice_date")  # repeated rows disagree
            continue
        if name in ("subtotal", "tax", "total"):
            value, ambiguous = _number(cells, columns, name, numeric, row)
            if value is None or ambiguous:
                inv.uncertain_fields.add(name)
        elif name == "currency":
            value = normalize_currency(raw)
            if value is None:
                inv.uncertain_fields.add(name)
        else:
            value = raw
        current = getattr(inv, name)
        if current is None and value is not None:
            setattr(inv, name, value)
            inv.evidence[name] = Evidence(page=None, snippet=raw[:120], sheet=sheet, row=row)
        elif current is not None and value is not None and value != current:
            inv.uncertain_fields.add(name)
