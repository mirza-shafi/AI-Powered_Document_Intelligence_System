"""Persistence of extracted invoices and line items."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import CorrectionHistory, Invoice, InvoiceLineItem, ValidationError
from app.services.extraction.normalize import normalize_invoice_number, normalize_name
from app.services.extraction.service import UnitOutcome

DEFAULT_KEY_FIELDS = ("supplier", "invoice_number", "total")


def duplicate_key(
    supplier: str | None,
    number: str | None,
    total: Decimal | None,
    *,
    invoice_date: date | None = None,
    customer: str | None = None,
    fields: Sequence[str] = DEFAULT_KEY_FIELDS,
) -> str | None:
    """Normalised key for duplicate detection; None when any configured part is missing."""
    parts = {
        "supplier": normalize_name(supplier),
        "invoice_number": normalize_invoice_number(number),
        "total": None if total is None else f"{Decimal(total).normalize():f}",
        "invoice_date": invoice_date.isoformat() if invoice_date else None,
        "customer": normalize_name(customer),
    }
    values = [parts[f] for f in fields]
    if any(v is None for v in values):
        return None
    return "|".join(values)  # type: ignore[arg-type]


def replace_invoices(
    session: Session,
    document_id: uuid.UUID,
    outcomes: list[UnitOutcome],
    key_fields: Sequence[str] = DEFAULT_KEY_FIELDS,
) -> list[Invoice]:
    """Reprocessing replaces a document's invoices as a set (cascades to line items and validation rows)."""
    session.execute(delete(Invoice).where(Invoice.document_id == document_id))
    saved = []
    sequence = 0
    for outcome in outcomes:
        inv = outcome.invoice
        if inv is None:
            continue
        sequence += 1
        evidence = {k: {kk: vv for kk, vv in asdict(v).items() if vv is not None} for k, v in inv.evidence.items()}
        row = Invoice(
            document_id=document_id,
            sequence_in_document=sequence,
            page_start=inv.page_start,
            page_end=inv.page_end,
            sheet_name=inv.sheet_name,
            row_start=inv.row_start,
            row_end=inv.row_end,
            invoice_number=(inv.invoice_number or None) and inv.invoice_number[:128],
            invoice_number_normalized=normalize_invoice_number(inv.invoice_number),
            invoice_date=inv.invoice_date,
            supplier_name=(inv.supplier_name or None) and inv.supplier_name[:255],
            supplier_name_normalized=(normalize_name(inv.supplier_name) or None)
            and normalize_name(inv.supplier_name)[:255],
            customer_name=(inv.customer_name or None) and inv.customer_name[:255],
            subtotal=inv.subtotal,
            tax=inv.tax,
            total=inv.total,
            currency=inv.currency,
            field_evidence=evidence or None,
            raw_extraction={
                "model_output": outcome.raw,
                "invoice_date_raw": inv.invoice_date_raw,
                "uncertain_fields": sorted(inv.uncertain_fields),
                "ungrounded_fields": sorted(inv.ungrounded_fields),
                "raw_values": inv.raw_values,
                "date_ambiguous": inv.date_ambiguous,
                "review_reasons": outcome.review_reasons,
            },
            extraction_method=inv.extraction_method,
            llm_model=outcome.model,
            prompt_version=outcome.prompt_version,
            duplicate_key=duplicate_key(
                inv.supplier_name,
                inv.invoice_number,
                inv.total,
                invoice_date=inv.invoice_date,
                customer=inv.customer_name,
                fields=key_fields,
            ),
            requires_review=bool(outcome.review_reasons),
        )
        session.add(row)
        session.flush()
        for n, item in enumerate(inv.line_items, start=1):
            session.add(
                InvoiceLineItem(
                    invoice_id=row.id,
                    line_number=n,
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    amount=item.amount,
                    source_page=item.source_page,
                    source_sheet=item.source_sheet,
                    source_row=item.source_row,
                )
            )
        saved.append(row)
    session.flush()
    return saved


def list_document_invoices(
    session: Session, document_id: uuid.UUID, offset: int, limit: int
) -> tuple[list[Invoice], int]:
    total = session.scalar(select(func.count(Invoice.id)).where(Invoice.document_id == document_id)) or 0
    rows = session.scalars(
        select(Invoice)
        .where(Invoice.document_id == document_id)
        .order_by(Invoice.sequence_in_document)
        .offset(offset)
        .limit(limit)
    )
    return list(rows), total


def line_items_for(session: Session, invoice_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[InvoiceLineItem]]:
    out: dict[uuid.UUID, list[InvoiceLineItem]] = {i: [] for i in invoice_ids}
    if invoice_ids:
        rows = session.scalars(
            select(InvoiceLineItem)
            .where(InvoiceLineItem.invoice_id.in_(invoice_ids))
            .order_by(InvoiceLineItem.invoice_id, InvoiceLineItem.line_number)
        )
        for row in rows:
            out[row.invoice_id].append(row)
    return out


def validation_errors_for(session: Session, invoice_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[ValidationError]]:
    out: dict[uuid.UUID, list[ValidationError]] = {i: [] for i in invoice_ids}
    if invoice_ids:
        rows = session.scalars(
            select(ValidationError)
            .where(ValidationError.invoice_id.in_(invoice_ids))
            .order_by(ValidationError.invoice_id, ValidationError.id)
        )
        for row in rows:
            out[row.invoice_id].append(row)
    return out


def list_validation_errors(
    session: Session, document_id: uuid.UUID, *, severity: str | None, offset: int, limit: int
) -> tuple[list[ValidationError], int]:
    base = select(ValidationError).where(ValidationError.document_id == document_id)
    if severity:
        base = base.where(ValidationError.severity == severity)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.scalars(base.order_by(ValidationError.invoice_id, ValidationError.id).offset(offset).limit(limit))
    return list(rows), total


def list_corrections(
    session: Session, invoice_id: uuid.UUID, offset: int, limit: int
) -> tuple[list[CorrectionHistory], int]:
    base = select(CorrectionHistory).where(CorrectionHistory.invoice_id == invoice_id)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.scalars(
        base.order_by(CorrectionHistory.created_at, CorrectionHistory.id).offset(offset).limit(limit)
    )
    return list(rows), total


def has_corrections(session: Session, document_id: uuid.UUID) -> bool:
    return bool(
        session.scalar(
            # Only corrections on the current invoices: those kept from before a forced reprocess
            # (invoice_id NULL) do not block the next reprocess.
            select(func.count(CorrectionHistory.id)).where(
                CorrectionHistory.document_id == document_id, CorrectionHistory.invoice_id.is_not(None)
            )
        )
    )
