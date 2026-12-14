"""Keyword search: PostgreSQL full-text over page text, and structured invoice filters."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Row, and_, func, literal_column, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentPage, Invoice
from app.repositories.documents import _escape_like
from app.services.extraction.normalize import normalize_invoice_number, normalize_name

# Highlight markers. Control characters are removed from the page text before ts_headline runs,
# so these can only come from ts_headline itself; the API turns them into structured segments.
START, STOP = "\x02", "\x03"
HEADLINE_OPTIONS = (
    f"StartSel={START}, StopSel={STOP}, MaxWords=35, MinWords=12, MaxFragments=2, FragmentDelimiter=' … '"
)


@dataclass(slots=True)
class TextHit:
    document_id: uuid.UUID
    document_name: str
    file_type: str
    page_number: int
    sheet_name: str | None
    rank: float
    snippet: list[tuple[str, bool]]  # (text, highlighted)


def split_headline(headline: str) -> list[tuple[str, bool]]:
    parts: list[tuple[str, bool]] = []
    rest = headline
    while rest:
        i = rest.find(START)
        if i < 0:
            parts.append((rest, False))
            break
        if i:
            parts.append((rest[:i], False))
        j = rest.find(STOP, i + 1)
        if j < 0:
            parts.append((rest[i + 1 :], True))
            break
        parts.append((rest[i + 1 : j], True))
        rest = rest[j + 1 :]
    return [(t.replace(START, "").replace(STOP, ""), h) for t, h in parts if t]


def search_text(
    session: Session,
    q: str,
    *,
    offset: int,
    limit: int,
    document_id: uuid.UUID | None = None,
    file_type: str | None = None,
    status: str | None = None,
) -> tuple[list[TextHit], int]:
    query = func.websearch_to_tsquery("simple", q)
    conds = [DocumentPage.text_search.op("@@")(query)]
    if document_id:
        conds.append(DocumentPage.document_id == document_id)
    if file_type:
        conds.append(Document.file_type == file_type)
    if status:
        conds.append(Document.status == status)
    base = select(DocumentPage.id).join(Document, Document.id == DocumentPage.document_id).where(and_(*conds))
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    if total == 0:
        return [], 0

    rank = func.ts_rank_cd(DocumentPage.text_search, query).label("rank")
    top = (
        select(DocumentPage.id.label("page_id"), rank)
        .join(Document, Document.id == DocumentPage.document_id)
        .where(and_(*conds))
        .order_by(rank.desc(), DocumentPage.document_id, DocumentPage.page_number)
        .offset(offset)
        .limit(limit)
        .subquery()
    )
    clean = func.regexp_replace(func.coalesce(DocumentPage.text, ""), "[\\x01-\\x08]", "", "g")
    headline = func.ts_headline(literal_column("'simple'::regconfig"), clean, query, HEADLINE_OPTIONS)
    rows: list[Row] = session.execute(
        select(
            DocumentPage.document_id,
            Document.original_filename,
            Document.file_type,
            DocumentPage.page_number,
            DocumentPage.sheet_name,
            top.c.rank,
            headline,
        )
        .join(top, top.c.page_id == DocumentPage.id)
        .join(Document, Document.id == DocumentPage.document_id)
        .order_by(top.c.rank.desc(), DocumentPage.document_id, DocumentPage.page_number)
    ).all()
    hits = [
        TextHit(d, name, ft, page, sheet, round(float(r), 6), split_headline(h or ""))
        for d, name, ft, page, sheet, r, h in rows
    ]
    return hits, total


@dataclass(slots=True)
class InvoiceFilters:
    invoice_number: str | None = None
    supplier: str | None = None
    customer: str | None = None
    document_name: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    status: str | None = None
    currency: str | None = None
    requires_review: bool | None = None
    document_id: uuid.UUID | None = None


def search_invoices(
    session: Session, f: InvoiceFilters, *, offset: int, limit: int
) -> tuple[list[tuple[Invoice, Document]], int]:
    conds = []
    if f.invoice_number and (n := normalize_invoice_number(f.invoice_number)):
        conds.append(Invoice.invoice_number_normalized.ilike(f"%{_escape_like(n)}%", escape="\\"))
    if f.supplier and (s := normalize_name(f.supplier)):
        conds.append(Invoice.supplier_name_normalized.ilike(f"%{_escape_like(s)}%", escape="\\"))
    if f.customer:
        conds.append(Invoice.customer_name.ilike(f"%{_escape_like(f.customer.strip())}%", escape="\\"))
    if f.document_name:
        conds.append(Document.original_filename.ilike(f"%{_escape_like(f.document_name.strip())}%", escape="\\"))
    if f.date_from:
        conds.append(Invoice.invoice_date >= f.date_from)
    if f.date_to:
        conds.append(Invoice.invoice_date <= f.date_to)
    if f.status:
        conds.append(Document.status == f.status)
    if f.currency:
        conds.append(Invoice.currency == f.currency.upper())
    if f.requires_review is not None:
        conds.append(Invoice.requires_review.is_(f.requires_review))
    if f.document_id:
        conds.append(Invoice.document_id == f.document_id)
    base = select(Invoice, Document).join(Document, Document.id == Invoice.document_id).where(and_(*conds))
    total = session.scalar(select(func.count()).select_from(base.with_only_columns(Invoice.id).subquery())) or 0
    rows = session.execute(
        base.order_by(Invoice.invoice_date.desc().nulls_last(), Invoice.created_at.desc(), Invoice.id)
        .offset(offset)
        .limit(limit)
    ).all()
    return [(i, d) for i, d in rows], total
