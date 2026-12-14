"""Deterministic invoice validation. Pure Python on Decimal values; no LLM, no database access.

Each rule returns ValidationResult rows (rule code, severity, field, expected, actual, message).
Any error-severity result means the invoice requires manual review. Duplicate detection needs other
invoices, so the caller passes in the duplicate matches it found (see services/validation/service.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from app.services.validation.currencies import ISO_4217

Severity = Literal["error", "warning", "info"]

# Missing one of these makes the record unusable for posting: error. Others: warning.
REQUIRED_ERROR_FIELDS = ("invoice_number", "invoice_date", "supplier_name", "total")
REQUIRED_WARNING_FIELDS = ("customer_name", "subtotal", "tax", "currency")
AMOUNT_FIELDS = ("subtotal", "tax", "total")
FIELD_LABELS = {
    "invoice_number": "Invoice number",
    "invoice_date": "Invoice date",
    "supplier_name": "Supplier",
    "customer_name": "Customer",
    "subtotal": "Subtotal",
    "tax": "Tax",
    "total": "Total",
    "currency": "Currency",
}
DUPLICATE_FIELD_LABELS = {
    "supplier": "supplier",
    "invoice_number": "invoice number",
    "total": "total",
    "invoice_date": "invoice date",
    "customer": "customer",
}
DEFAULT_DUPLICATE_FIELDS = ("supplier", "invoice_number", "total")
MIN_PLAUSIBLE_DATE = date(2000, 1, 1)


@dataclass(slots=True)
class LineInput:
    line_number: int
    description: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    amount: Decimal | None = None
    line_item_id: int | None = None


@dataclass(slots=True)
class InvoiceInput:
    invoice_number: str | None = None
    invoice_date: date | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    total: Decimal | None = None
    currency: str | None = None
    line_items: list[LineInput] = field(default_factory=list)
    # Extraction context (empty after a human correction of the field).
    raw_values: dict[str, str] = field(default_factory=dict)
    ungrounded_fields: set[str] = field(default_factory=set)
    date_ambiguous: bool = False
    extraction_review_reasons: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DuplicateMatch:
    invoice_id: str
    document_id: str
    document_name: str | None = None


@dataclass(slots=True, frozen=True)
class ValidationResult:
    rule_code: str
    severity: Severity
    message: str
    field: str | None = None
    expected: str | None = None
    actual: str | None = None
    line_number: int | None = None
    line_item_id: int | None = None


def _fmt(d: Decimal | None) -> str | None:
    return None if d is None else f"{d.normalize():f}"


def _q(d: Decimal) -> Decimal:
    return d.quantize(Decimal("0.0001"))


def _check_fields(inv: InvoiceInput) -> list[ValidationResult]:
    out: list[ValidationResult] = []
    for name in REQUIRED_ERROR_FIELDS + REQUIRED_WARNING_FIELDS:
        value = getattr(inv, name)
        if value not in (None, ""):
            continue
        label = FIELD_LABELS[name]
        raw = inv.raw_values.get(name)
        if name in inv.ungrounded_fields:
            out.append(
                ValidationResult(
                    "VALUE_NOT_IN_SOURCE",
                    "error",
                    f"{label} returned by extraction was not found in the document text",
                    field=name,
                    actual=raw,
                )
            )
        elif name in AMOUNT_FIELDS and raw:
            out.append(
                ValidationResult(
                    "INVALID_NUMERIC", "error", f"{label} '{raw}' is not a valid amount", field=name, actual=raw
                )
            )
        elif name == "invoice_date" and (raw or inv.date_ambiguous):
            if inv.date_ambiguous:
                out.append(
                    ValidationResult(
                        "AMBIGUOUS_DATE",
                        "error",
                        f"Invoice date '{raw}' could be read as day/month or month/day",
                        field=name,
                        actual=raw,
                    )
                )
            else:
                out.append(
                    ValidationResult(
                        "INVALID_DATE", "error", f"Invoice date '{raw}' is not a valid date", field=name, actual=raw
                    )
                )
        elif name == "currency" and raw:
            out.append(
                ValidationResult(
                    "INVALID_CURRENCY", "error", f"Currency '{raw}' is not an ISO 4217 code", field=name, actual=raw
                )
            )
        else:
            severity: Severity = "error" if name in REQUIRED_ERROR_FIELDS else "warning"
            out.append(ValidationResult("MISSING_FIELD", severity, f"{label} is missing", field=name))
    return out


def _check_values(inv: InvoiceInput, today: date) -> list[ValidationResult]:
    out: list[ValidationResult] = []
    if inv.currency and inv.currency not in ISO_4217:
        out.append(
            ValidationResult(
                "INVALID_CURRENCY",
                "error",
                f"Currency '{inv.currency}' is not an ISO 4217 code",
                field="currency",
                actual=inv.currency,
            )
        )
    if inv.invoice_date is not None:
        if inv.invoice_date > today + timedelta(days=1):
            out.append(
                ValidationResult(
                    "FUTURE_DATE",
                    "warning",
                    "Invoice date is in the future",
                    field="invoice_date",
                    actual=inv.invoice_date.isoformat(),
                )
            )
        elif inv.invoice_date < MIN_PLAUSIBLE_DATE:
            out.append(
                ValidationResult(
                    "IMPLAUSIBLE_DATE",
                    "warning",
                    "Invoice date is before 2000",
                    field="invoice_date",
                    actual=inv.invoice_date.isoformat(),
                )
            )
    for name in AMOUNT_FIELDS:
        value = getattr(inv, name)
        if value is not None and value < 0:
            out.append(
                ValidationResult(
                    "NEGATIVE_AMOUNT",
                    "warning",
                    f"{FIELD_LABELS[name]} is negative (credit note?)",
                    field=name,
                    actual=_fmt(value),
                )
            )
    if inv.tax is not None and inv.subtotal is not None and inv.subtotal > 0 and inv.tax > inv.subtotal:
        out.append(
            ValidationResult(
                "TAX_EXCEEDS_SUBTOTAL",
                "warning",
                "Tax is larger than the subtotal",
                field="tax",
                expected=f"<= {_fmt(inv.subtotal)}",
                actual=_fmt(inv.tax),
            )
        )
    return out


def _check_arithmetic(inv: InvoiceInput, tol: Decimal) -> list[ValidationResult]:
    out: list[ValidationResult] = []
    for li in inv.line_items:
        if li.amount is None:
            if li.quantity is not None or li.unit_price is not None or li.description:
                out.append(
                    ValidationResult(
                        "LINE_AMOUNT_MISSING",
                        "warning",
                        f"Line {li.line_number}: amount is missing",
                        field="line_items.amount",
                        line_number=li.line_number,
                        line_item_id=li.line_item_id,
                    )
                )
            continue
        if li.quantity is not None and li.unit_price is not None:
            expected = _q(li.quantity * li.unit_price)
            if abs(expected - li.amount) > tol:
                out.append(
                    ValidationResult(
                        "LINE_AMOUNT_MISMATCH",
                        "error",
                        f"Line {li.line_number}: quantity x unit price = {_fmt(expected)}, "
                        f"but amount is {_fmt(li.amount)}",
                        field="line_items.amount",
                        expected=_fmt(expected),
                        actual=_fmt(li.amount),
                        line_number=li.line_number,
                        line_item_id=li.line_item_id,
                    )
                )

    amounts = [li.amount for li in inv.line_items]
    if inv.subtotal is not None and amounts and all(a is not None for a in amounts):
        line_sum = sum(amounts, Decimal("0"))
        if abs(line_sum - inv.subtotal) > tol:
            out.append(
                ValidationResult(
                    "SUBTOTAL_MISMATCH",
                    "error",
                    f"Line items add up to {_fmt(line_sum)}, but the subtotal is {_fmt(inv.subtotal)}",
                    field="subtotal",
                    expected=_fmt(line_sum),
                    actual=_fmt(inv.subtotal),
                )
            )

    if inv.total is not None and inv.subtotal is not None:
        expected_total = inv.subtotal + (inv.tax or Decimal("0"))
        if abs(expected_total - inv.total) > tol:
            tax_note = "" if inv.tax is not None else " (tax missing, counted as 0)"
            out.append(
                ValidationResult(
                    "TOTAL_MISMATCH",
                    "error",
                    f"Subtotal + tax = {_fmt(expected_total)}{tax_note}, but the total is {_fmt(inv.total)}",
                    field="total",
                    expected=_fmt(expected_total),
                    actual=_fmt(inv.total),
                )
            )
    elif inv.total is not None and inv.subtotal is None and amounts and all(a is not None for a in amounts):
        expected_total = sum(amounts, Decimal("0")) + (inv.tax or Decimal("0"))
        if abs(expected_total - inv.total) > tol:
            out.append(
                ValidationResult(
                    "TOTAL_MISMATCH",
                    "error",
                    f"Line items + tax = {_fmt(expected_total)}, but the total is {_fmt(inv.total)}",
                    field="total",
                    expected=_fmt(expected_total),
                    actual=_fmt(inv.total),
                )
            )
    return out


def validate_invoice(
    inv: InvoiceInput,
    *,
    tolerance: Decimal,
    duplicates: list[DuplicateMatch] | None = None,
    document_currencies: set[str] | None = None,
    today: date | None = None,
    duplicate_fields: tuple[str, ...] | list[str] = DEFAULT_DUPLICATE_FIELDS,
) -> list[ValidationResult]:
    """Run every rule. `document_currencies`: currencies of the other invoices in the same document."""
    today = today or date.today()
    results = _check_fields(inv) + _check_values(inv, today) + _check_arithmetic(inv, tolerance)

    if inv.currency and document_currencies and (document_currencies - {inv.currency}):
        others = ", ".join(sorted(document_currencies - {inv.currency}))
        results.append(
            ValidationResult(
                "CURRENCY_INCONSISTENT",
                "warning",
                f"Other invoices in this document use {others}",
                field="currency",
                expected=others,
                actual=inv.currency,
            )
        )
    same = ", ".join(DUPLICATE_FIELD_LABELS.get(f, f) for f in duplicate_fields)
    for dup in duplicates or []:
        where = f" in '{dup.document_name}'" if dup.document_name else ""
        results.append(
            ValidationResult(
                "DUPLICATE_INVOICE",
                "error",
                f"Same {same} as invoice {dup.invoice_id}{where}",
                field="invoice_number",
                actual=dup.invoice_id,
            )
        )
    if inv.extraction_review_reasons:
        # Error severity: truncated input, unclear boundaries or uncertain fields must reach a person.
        results.append(
            ValidationResult(
                "EXTRACTION_NEEDS_REVIEW",
                "error",
                "Extraction flagged this invoice: " + "; ".join(inv.extraction_review_reasons),
            )
        )
    return results


def requires_review(results: list[ValidationResult]) -> bool:
    return any(r.severity == "error" for r in results)
