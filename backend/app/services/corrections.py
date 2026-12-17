"""Manual correction of invoice fields and line items, with history and revalidation.

Optimistic locking: the client sends the version it edited; a mismatch is a 409 so two reviewers
cannot silently overwrite each other. Every changed value gets one correction_history row.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models import CorrectionHistory, Document, Invoice, InvoiceLineItem
from app.repositories.invoices import duplicate_key
from app.schemas.invoices import InvoiceCorrection
from app.services import jobs
from app.services.extraction.normalize import normalize_invoice_number, normalize_name
from app.services.validation.service import EXTRACTION_CONFIRMED, validate_stored_invoice

# Other invoices re-checked after a correction changes a duplicate key (bounded: one request, one transaction).
MAX_DUPLICATE_PEERS = 50

LINE_FIELDS = ("description", "quantity", "unit_price", "amount")


def _text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return f"{value.normalize():f}"
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _same(old: object, new: object) -> bool:
    return old == new  # Decimal("1.0") == Decimal("1.00"): a change of scale alone is not a correction


def _line_summary(li: InvoiceLineItem) -> str:
    return " | ".join(_text(getattr(li, f)) or "" for f in LINE_FIELDS)


def apply_correction(session: Session, invoice_id: uuid.UUID, body: InvoiceCorrection, settings: Settings) -> Invoice:
    # Lock order: document, then invoice (the reprocess endpoint locks the document too). With the document
    # locked, a reprocess cannot be queued between the status check below and this commit.
    document_id = session.scalar(select(Invoice.document_id).where(Invoice.id == invoice_id))
    if document_id is None:
        raise AppError("NOT_FOUND", "Invoice not found", 404)
    document = session.get(Document, document_id, with_for_update=True)
    invoice = session.get(Invoice, invoice_id, with_for_update=True, populate_existing=True)
    if document is None or invoice is None:  # replaced by a reprocess that finished in between
        raise AppError("NOT_FOUND", "Invoice not found", 404)
    if document.status in jobs.ACTIVE_STATUSES:
        raise AppError("DOCUMENT_BUSY", "The document is being processed; try again when it finishes", 409)
    if body.version != invoice.version:
        raise AppError(
            "VERSION_CONFLICT",
            f"The invoice changed since you loaded it (current version {invoice.version}); reload and retry",
            409,
        )

    new_version = invoice.version + 1
    history: list[CorrectionHistory] = []

    def record(field: str, old: object, new: object, line_item_id: int | None = None) -> None:
        history.append(
            CorrectionHistory(
                document_id=invoice.document_id,
                invoice_id=invoice.id,
                invoice_number=invoice.invoice_number,
                line_item_id=line_item_id,
                field_name=field,
                old_value=_text(old),
                new_value=_text(new),
                corrected_by=body.corrected_by,
                reason=body.reason,
                invoice_version=new_version,
            )
        )

    for field, new in body.changes.model_dump(exclude_unset=True).items():
        old = getattr(invoice, field)
        if not _same(old, new):
            setattr(invoice, field, new)
            record(field, old, new)

    if body.line_items:
        existing = {
            li.id: li for li in session.scalars(select(InvoiceLineItem).where(InvoiceLineItem.invoice_id == invoice.id))
        }
        next_number = (
            session.scalar(
                select(func.coalesce(func.max(InvoiceLineItem.line_number), 0)).where(
                    InvoiceLineItem.invoice_id == invoice.id
                )
            )
            or 0
        ) + 1
        for change in body.line_items:
            if change.id is not None:
                li = existing.get(change.id)
                if li is None:
                    raise AppError("LINE_ITEM_NOT_FOUND", f"Line item {change.id} does not belong to this invoice", 422)
                if change.delete:
                    record(f"line_items[{li.line_number}]", _line_summary(li), None, li.id)
                    session.delete(li)
                    continue
                for field in change.model_dump(exclude_unset=True).keys() & set(LINE_FIELDS):
                    new = getattr(change, field)
                    old = getattr(li, field)
                    if not _same(old, new):
                        setattr(li, field, new)
                        record(f"line_items[{li.line_number}].{field}", old, new, li.id)
            else:
                li = InvoiceLineItem(
                    invoice_id=invoice.id,
                    line_number=next_number,
                    description=change.description,
                    quantity=change.quantity,
                    unit_price=change.unit_price,
                    amount=change.amount,
                )
                next_number += 1
                session.add(li)
                session.flush()
                record(f"line_items[{li.line_number}]", None, _line_summary(li), li.id)

    if body.confirm_extraction and (invoice.raw_extraction or {}).get("review_reasons"):
        already = session.scalar(
            select(func.count(CorrectionHistory.id)).where(
                CorrectionHistory.invoice_id == invoice.id, CorrectionHistory.field_name == EXTRACTION_CONFIRMED
            )
        )
        if not already:
            record(EXTRACTION_CONFIRMED, None, "confirmed")

    if not history:
        raise AppError("NO_CHANGES", "The request does not change any value", 422)

    invoice.invoice_number_normalized = normalize_invoice_number(invoice.invoice_number)
    supplier_norm = normalize_name(invoice.supplier_name)
    invoice.supplier_name_normalized = supplier_norm[:255] if supplier_norm else None
    old_key = invoice.duplicate_key
    invoice.duplicate_key = duplicate_key(
        invoice.supplier_name,
        invoice.invoice_number,
        invoice.total,
        invoice_date=invoice.invoice_date,
        customer=invoice.customer_name,
        fields=settings.duplicate_key_fields,
    )
    invoice.version = new_version
    session.add_all(history)
    session.flush()

    results = validate_stored_invoice(session, invoice, settings)
    if old_key != invoice.duplicate_key:
        _revalidate_duplicate_peers(session, invoice, {old_key, invoice.duplicate_key} - {None}, settings)

    previous = _refresh_status(session, document)
    jobs.add_history(
        session,
        document.id,
        "invoice_corrected",
        from_status=previous,
        to_status=document.status,
        message=f"Invoice {invoice.sequence_in_document} corrected ({len(history)} change(s))",
        details={
            "invoice_id": str(invoice.id),
            "version": new_version,
            "fields": sorted({h.field_name for h in history}),
            "validation_errors": sum(r.severity == "error" for r in results),
        },
    )
    session.commit()
    return invoice


def _refresh_status(session: Session, document: Document) -> str:
    """The document needs review while any of its invoices does. Returns the previous status."""
    pending = session.scalar(
        select(func.count(Invoice.id)).where(Invoice.document_id == document.id, Invoice.requires_review)
    )
    previous = document.status
    if document.status in ("completed", "requires_review"):
        # document.error_message holds pipeline-level problems (invoices that could not be extracted,
        # no invoices found). Corrections cannot fix those; only a reprocess clears them.
        document.status = "requires_review" if (pending or document.error_message) else "completed"
    return previous


def _revalidate_duplicate_peers(session: Session, invoice: Invoice, keys: set[str], settings: Settings) -> None:
    """A changed duplicate key can create or remove DUPLICATE_INVOICE on other invoices (the later copy is
    the one flagged). Re-check every other invoice with the old or new key, except those whose document is
    being processed (the pipeline validates them itself)."""
    if not keys:
        return
    peers = session.scalars(
        select(Invoice)
        .join(Document, Document.id == Invoice.document_id)
        .where(
            Invoice.duplicate_key.in_(keys),
            Invoice.id != invoice.id,
            Document.status.in_(("completed", "requires_review")),
        )
        .order_by(Invoice.created_at, Invoice.sequence_in_document)
        .limit(MAX_DUPLICATE_PEERS)
    ).all()
    for peer in peers:
        before = peer.requires_review
        validate_stored_invoice(session, peer, settings)
        if peer.document_id != invoice.document_id and before != peer.requires_review:
            other = session.get(Document, peer.document_id)
            if other is not None:
                previous = _refresh_status(session, other)
                jobs.add_history(
                    session,
                    other.id,
                    "invoice_revalidated",
                    from_status=previous,
                    to_status=other.status,
                    message=f"Invoice {peer.sequence_in_document} revalidated after a duplicate changed",
                    details={"invoice_id": str(peer.id), "cause_invoice_id": str(invoice.id)},
                )
