"""Run a cross-verification between two processed documents and store the results.

Runs synchronously: matching is in-memory numpy work on already-extracted invoices (bounded by
VERIFY_MAX_INVOICES_PER_SIDE), so it finishes within a request. Source refs and the invoice values
are frozen into each result, so results stay readable after either document is reprocessed.
"""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models import Document, Invoice, VerificationResult, VerificationRun
from app.services.verification.matching import MatchConfig, Side, match

log = logging.getLogger(__name__)

SPREADSHEET_TYPES = {"xlsx", "xls", "csv"}
READY_STATUSES = {"completed", "requires_review"}


def match_config(settings: Settings) -> MatchConfig:
    return MatchConfig(
        weight_invoice_number=settings.verify_weight_invoice_number,
        weight_supplier=settings.verify_weight_supplier,
        weight_date=settings.verify_weight_date,
        weight_total=settings.verify_weight_total,
        date_window_days=settings.verify_date_window_days,
        auto_match_threshold=settings.verify_auto_match_threshold,
        review_threshold=settings.verify_review_threshold,
        tolerance=settings.validation_rounding_tolerance,
    )


def _fmt(value: Decimal | None) -> str | None:
    return None if value is None else f"{value.normalize():f}"


def _ref(inv: Invoice, doc: Document) -> dict:
    ref: dict = {
        "document_id": str(doc.id),
        "document_name": doc.original_filename,
        "invoice_id": str(inv.id),
        "invoice_number": inv.invoice_number,
        "supplier_name": inv.supplier_name,
        "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
        "total": _fmt(inv.total),
        "currency": inv.currency,
    }
    if inv.sheet_name is not None:
        ref.update(sheet_name=inv.sheet_name, row_start=inv.row_start, row_end=inv.row_end)
    else:
        ref.update(page_start=inv.page_start, page_end=inv.page_end)
    return ref


def _side(inv: Invoice) -> Side:
    return Side(
        key=str(inv.id),
        invoice_number=inv.invoice_number,
        invoice_number_normalized=inv.invoice_number_normalized,
        invoice_date=inv.invoice_date,
        supplier_name=inv.supplier_name,
        supplier_name_normalized=inv.supplier_name_normalized,
        customer_name=inv.customer_name,
        subtotal=inv.subtotal,
        tax=inv.tax,
        total=inv.total,
        currency=inv.currency,
        duplicate_key=inv.duplicate_key,
    )


def _load(session: Session, document_id: uuid.UUID) -> Document:
    doc = session.get(Document, document_id)
    if doc is None:
        raise AppError("NOT_FOUND", "Document not found", 404, details=[{"document_id": str(document_id)}])
    if doc.status not in READY_STATUSES:
        raise AppError(
            "DOCUMENT_NOT_READY",
            f"'{doc.original_filename}' is {doc.status}; only processed documents can be verified",
            409,
        )
    return doc


def run_verification(session: Session, left_id: uuid.UUID, right_id: uuid.UUID, settings: Settings) -> VerificationRun:
    if left_id == right_id:
        raise AppError("SAME_DOCUMENT", "Choose two different documents", 422)
    left_doc, right_doc = _load(session, left_id), _load(session, right_id)
    left_sheet, right_sheet = left_doc.file_type in SPREADSHEET_TYPES, right_doc.file_type in SPREADSHEET_TYPES
    if left_sheet and right_sheet:
        raise AppError("UNSUPPORTED_COMBINATION", "At least one side must be a PDF or image document", 422)
    kind = "pdf_spreadsheet" if (left_sheet or right_sheet) else "pdf_pdf"

    def invoices(doc_id: uuid.UUID) -> list[Invoice]:
        return list(
            session.scalars(select(Invoice).where(Invoice.document_id == doc_id).order_by(Invoice.sequence_in_document))
        )

    left_inv, right_inv = invoices(left_id), invoices(right_id)
    limit = settings.verify_max_invoices_per_side
    if len(left_inv) > limit or len(right_inv) > limit:
        raise AppError("TOO_MANY_INVOICES", f"Each side may have at most {limit} invoices", 422)

    cfg = match_config(settings)
    run = VerificationRun(
        kind=kind,
        status="processing",
        left_document_id=left_id,
        right_document_id=right_id,
        config=cfg.as_dict(),
    )
    session.add(run)
    session.flush()
    try:
        by_id = {str(i.id): (i, left_doc) for i in left_inv} | {str(i.id): (i, right_doc) for i in right_inv}
        outcomes = match([_side(i) for i in left_inv], [_side(i) for i in right_inv], cfg)
        for o in outcomes:
            left_ref = _ref(*by_id[o.left]) if o.left else None
            right_ref = _ref(*by_id[o.right]) if o.right else None
            if o.duplicate_of:
                target = left_ref if left_ref is not None else right_ref
                target["duplicate_of_invoice_id"] = o.duplicate_of  # type: ignore[index]
            session.add(
                VerificationResult(
                    run_id=run.id,
                    outcome=o.outcome,
                    left_invoice_id=uuid.UUID(o.left) if o.left else None,
                    right_invoice_id=uuid.UUID(o.right) if o.right else None,
                    score=Decimal(str(o.score)) if o.score is not None else None,
                    score_breakdown=o.breakdown,
                    discrepancies=[d.as_dict() for d in o.discrepancies] or None,
                    left_ref=left_ref,
                    right_ref=right_ref,
                    requires_review=o.requires_review,
                )
            )
        counts = Counter(o.outcome for o in outcomes)
        run.summary = {
            "left_invoices": len(left_inv),
            "right_invoices": len(right_inv),
            "outcomes": dict(sorted(counts.items())),
            "requires_review": sum(o.requires_review for o in outcomes),
            "discrepancies": sum(len(o.discrepancies) for o in outcomes),
        }
        run.status = "completed"
    except Exception:
        log.exception("verification failed", extra={"run_id": str(run.id)})
        session.rollback()
        failed = VerificationRun(
            id=run.id,
            kind=kind,
            status="failed",
            left_document_id=left_id,
            right_document_id=right_id,
            config=cfg.as_dict(),
            error_message="Verification failed unexpectedly",
        )
        run = session.merge(failed)
    run.finished_at = datetime.now(UTC)
    session.commit()
    return run
