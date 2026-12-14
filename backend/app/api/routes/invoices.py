"""Invoice endpoints: detail, manual correction (with revalidation), correction history."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.deps import DbDep, PageDep, SettingsDep
from app.api.routes.documents import invoice_out
from app.core.errors import AppError
from app.models import Invoice
from app.repositories import invoices as inv_repo
from app.schemas.common import Page
from app.schemas.errors import ErrorResponse
from app.schemas.invoices import CorrectionOut, InvoiceCorrection, InvoiceOut
from app.services.corrections import apply_correction

router = APIRouter(prefix="/api/v1/invoices", tags=["invoices"])
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Invoice not found"}}


def _out(db, invoice: Invoice) -> InvoiceOut:
    lines = inv_repo.line_items_for(db, [invoice.id])[invoice.id]
    errors = inv_repo.validation_errors_for(db, [invoice.id])[invoice.id]
    return invoice_out(invoice, lines, errors)


@router.get("/{invoice_id}", response_model=InvoiceOut, responses=NOT_FOUND, summary="Invoice detail")
def get_invoice(invoice_id: uuid.UUID, db: DbDep) -> InvoiceOut:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise AppError("NOT_FOUND", "Invoice not found", 404)
    return _out(db, invoice)


@router.patch(
    "/{invoice_id}",
    response_model=InvoiceOut,
    responses={
        **NOT_FOUND,
        409: {"model": ErrorResponse, "description": "Version conflict or document busy"},
        422: {"model": ErrorResponse, "description": "Invalid or empty correction"},
    },
    summary="Correct invoice fields and line items; revalidates and records history",
)
def correct_invoice(invoice_id: uuid.UUID, body: InvoiceCorrection, db: DbDep, settings: SettingsDep) -> InvoiceOut:
    invoice = apply_correction(db, invoice_id, body, settings)
    return _out(db, invoice)


@router.get(
    "/{invoice_id}/corrections",
    response_model=Page[CorrectionOut],
    responses=NOT_FOUND,
    summary="Correction history",
)
def get_corrections(invoice_id: uuid.UUID, db: DbDep, paging: PageDep) -> Page[CorrectionOut]:
    if db.get(Invoice, invoice_id) is None:
        raise AppError("NOT_FOUND", "Invoice not found", 404)
    rows, total = inv_repo.list_corrections(db, invoice_id, paging.offset, paging.page_size)
    return Page(
        items=[CorrectionOut.model_validate(r) for r in rows], total=total, page=paging.page, page_size=paging.page_size
    )
