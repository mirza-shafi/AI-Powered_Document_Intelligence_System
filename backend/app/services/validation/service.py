"""Run validation for persisted invoices and store the results (replaced as a set on each run)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import CorrectionHistory, Document, Invoice, InvoiceLineItem, ValidationError
from app.services.validation.rules import (
    DuplicateMatch,
    InvoiceInput,
    LineInput,
    ValidationResult,
    requires_review,
    validate_invoice,
)

MAX_DUPLICATES_REPORTED = 5
SPREADSHEET_TYPES = ("xlsx", "xls", "csv")


@dataclass(slots=True)
class DocumentValidationSummary:
    invoices: int = 0
    requiring_review: int = 0
    errors: int = 0
    warnings: int = 0


def _corrected_fields(session: Session, invoice_id: uuid.UUID) -> set[str]:
    rows = session.scalars(select(CorrectionHistory.field_name).where(CorrectionHistory.invoice_id == invoice_id))
    return set(rows)


# Correction-history field name written when a person confirms the extraction flags without changing a value.
EXTRACTION_CONFIRMED = "extraction_review"
# Extraction reasons that name fields ("uncertain fields: total, tax"). Only those fields' corrections clear them.
_FIELD_REASON_PREFIXES = ("uncertain fields: ", "values not found in source text: ")


def open_review_reasons(reasons: list[str], corrected: set[str]) -> list[str]:
    """Extraction reasons still open after corrections.

    A field-specific reason loses the fields a person corrected (and disappears when none are left).
    Invoice-wide reasons (ambiguous boundaries, truncated input, LLM fallback) stay until a person
    explicitly confirms the extraction (EXTRACTION_CONFIRMED), which also clears the field reasons.
    """
    if EXTRACTION_CONFIRMED in corrected:
        return []
    touched = {f.split("[", 1)[0] for f in corrected}  # "line_items[3]" -> "line_items"
    out = []
    for reason in reasons:
        prefix = next((p for p in _FIELD_REASON_PREFIXES if reason.startswith(p)), None)
        if prefix is None:
            out.append(reason)
            continue
        left = [f for f in reason[len(prefix) :].split(", ") if f and f not in touched]
        if left:
            out.append(prefix + ", ".join(left))
    return out


def build_input(invoice: Invoice, lines: list[InvoiceLineItem], corrected: set[str]) -> InvoiceInput:
    """Map a stored invoice to rule input. Extraction context is dropped for fields a person corrected."""
    raw = invoice.raw_extraction or {}
    raw_values = {k: v for k, v in (raw.get("raw_values") or {}).items() if k not in corrected}
    ungrounded = {f for f in raw.get("ungrounded_fields") or [] if f not in corrected}
    return InvoiceInput(
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        supplier_name=invoice.supplier_name,
        customer_name=invoice.customer_name,
        subtotal=invoice.subtotal,
        tax=invoice.tax,
        total=invoice.total,
        currency=invoice.currency,
        line_items=[
            LineInput(
                line_number=li.line_number,
                description=li.description,
                quantity=li.quantity,
                unit_price=li.unit_price,
                amount=li.amount,
                line_item_id=li.id,
            )
            for li in lines
        ],
        raw_values=raw_values,
        ungrounded_fields=ungrounded,
        date_ambiguous=bool(raw.get("date_ambiguous")) and "invoice_date" not in corrected,
        extraction_review_reasons=open_review_reasons(list(raw.get("review_reasons") or []), corrected),
    )


def find_earlier_duplicates(session: Session, invoice: Invoice) -> list[DuplicateMatch]:
    """Invoices with the same duplicate key that were stored before this one.

    Only the later copy is flagged, so the original is not marked as a duplicate of its own copy.
    Ordering: (created_at, sequence_in_document, id) gives a stable order inside one transaction too.
    Documents (PDF, images) are compared with documents, spreadsheet rows with spreadsheet rows: a ledger
    row that records a PDF invoice is not a second submission. That pairing is cross-verification's job.
    """
    if not invoice.duplicate_key:
        return []
    file_type = session.scalar(select(Document.file_type).where(Document.id == invoice.document_id))
    same_kind = (
        Document.file_type.in_(SPREADSHEET_TYPES)
        if file_type in SPREADSHEET_TYPES
        else Document.file_type.not_in(SPREADSHEET_TYPES)
    )
    earlier = or_(
        Invoice.created_at < invoice.created_at,
        and_(
            Invoice.created_at == invoice.created_at,
            or_(
                Invoice.sequence_in_document < invoice.sequence_in_document,
                and_(Invoice.sequence_in_document == invoice.sequence_in_document, Invoice.id < invoice.id),
            ),
        ),
    )
    rows = session.execute(
        select(Invoice.id, Invoice.document_id, Document.original_filename)
        .join(Document, Document.id == Invoice.document_id)
        .where(Invoice.duplicate_key == invoice.duplicate_key, Invoice.id != invoice.id, earlier, same_kind)
        .order_by(Invoice.created_at, Invoice.sequence_in_document)
        .limit(MAX_DUPLICATES_REPORTED)
    )
    return [DuplicateMatch(invoice_id=str(i), document_id=str(d), document_name=n) for i, d, n in rows]


def validate_stored_invoice(session: Session, invoice: Invoice, settings: Settings) -> list[ValidationResult]:
    session.flush()  # make sure created_at / ids are populated
    session.refresh(invoice, ["created_at"])
    lines = list(
        session.scalars(
            select(InvoiceLineItem)
            .where(InvoiceLineItem.invoice_id == invoice.id)
            .order_by(InvoiceLineItem.line_number)
        )
    )
    corrected = _corrected_fields(session, invoice.id)
    data = build_input(invoice, lines, corrected)
    others = set(
        session.scalars(
            select(Invoice.currency).where(
                Invoice.document_id == invoice.document_id, Invoice.id != invoice.id, Invoice.currency.is_not(None)
            )
        )
    )
    results = validate_invoice(
        data,
        tolerance=settings.validation_rounding_tolerance,
        duplicates=find_earlier_duplicates(session, invoice),
        document_currencies=others,
        duplicate_fields=settings.duplicate_key_fields,
    )
    session.execute(delete(ValidationError).where(ValidationError.invoice_id == invoice.id))
    for r in results:
        session.add(
            ValidationError(
                document_id=invoice.document_id,
                invoice_id=invoice.id,
                line_item_id=r.line_item_id,
                rule_code=r.rule_code,
                severity=r.severity,
                field=r.field,
                expected=r.expected,
                actual=r.actual,
                message=r.message,
            )
        )
    invoice.requires_review = requires_review(results)
    session.flush()
    return results


def validate_document(session: Session, document_id: uuid.UUID, settings: Settings) -> DocumentValidationSummary:
    summary = DocumentValidationSummary()
    invoices = session.scalars(
        select(Invoice).where(Invoice.document_id == document_id).order_by(Invoice.sequence_in_document)
    ).all()
    for invoice in invoices:
        results = validate_stored_invoice(session, invoice, settings)
        summary.invoices += 1
        summary.requiring_review += invoice.requires_review
        summary.errors += sum(r.severity == "error" for r in results)
        summary.warnings += sum(r.severity == "warning" for r in results)
    return summary
