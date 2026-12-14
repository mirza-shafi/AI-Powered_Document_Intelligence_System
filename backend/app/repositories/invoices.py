"""Persistence of extracted invoices and line items."""

from __future__ import annotations

import uuid
from dataclasses import asdict

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceLineItem
from app.services.extraction.normalize import normalize_invoice_number, normalize_name
from app.services.extraction.service import UnitOutcome


def duplicate_key(supplier: str | None, number: str | None, total) -> str | None:
    """Normalised supplier + invoice number + total (configurable rule lives in validation)."""
    s, n = normalize_name(supplier), normalize_invoice_number(number)
    if not (s and n and total is not None):
        return None
    return f"{s}|{n}|{total.normalize():f}"


def replace_invoices(session: Session, document_id: uuid.UUID, outcomes: list[UnitOutcome]) -> list[Invoice]:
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
                "review_reasons": outcome.review_reasons,
            },
            extraction_method=inv.extraction_method,
            llm_model=outcome.model,
            prompt_version=outcome.prompt_version,
            duplicate_key=duplicate_key(inv.supplier_name, inv.invoice_number, inv.total),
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
