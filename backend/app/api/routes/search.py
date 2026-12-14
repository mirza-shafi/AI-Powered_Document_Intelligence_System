"""Keyword search (full-text over pages, structured invoice filters) and semantic search."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DbDep, EmbedderDep, PageDep, SettingsDep, VectorStoreDep
from app.core.errors import AppError
from app.repositories import search as search_repo
from app.schemas.common import Page
from app.schemas.documents import DocumentStatus, FileType
from app.schemas.errors import ErrorResponse
from app.schemas.search import InvoiceSearchItem, SemanticHit, SemanticSearchOut, SnippetPart, TextHitOut
from app.services.search.service import semantic_search

router = APIRouter(prefix="/api/v1/search", tags=["search"])

Text = Annotated[str | None, Query(max_length=200)]


@router.get("/text", response_model=Page[TextHitOut], summary="Full-text search over extracted page text")
def search_text(
    db: DbDep,
    paging: PageDep,
    q: Annotated[str, Query(min_length=1, max_length=500, description='Words, "quoted phrases", or -excluded')],
    document_id: Annotated[uuid.UUID | None, Query()] = None,
    file_type: FileType | None = None,
    status: DocumentStatus | None = None,
) -> Page[TextHitOut]:
    hits, total = search_repo.search_text(
        db,
        q,
        offset=paging.offset,
        limit=paging.page_size,
        document_id=document_id,
        file_type=file_type,
        status=status,
    )
    items = [
        TextHitOut(
            document_id=h.document_id,
            document_name=h.document_name,
            file_type=h.file_type,
            page_number=h.page_number,
            sheet_name=h.sheet_name,
            rank=h.rank,
            snippet=[SnippetPart(text=t, highlight=hl) for t, hl in h.snippet],
        )
        for h in hits
    ]
    return Page(items=items, total=total, page=paging.page, page_size=paging.page_size)


@router.get("/invoices", response_model=Page[InvoiceSearchItem], summary="Filter invoices across documents")
def search_invoices(
    db: DbDep,
    paging: PageDep,
    invoice_number: Text = None,
    supplier: Text = None,
    customer: Text = None,
    document_name: Text = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status: DocumentStatus | None = None,
    currency: Annotated[str | None, Query(pattern=r"^[A-Za-z]{3}$")] = None,
    requires_review: bool | None = None,
    document_id: Annotated[uuid.UUID | None, Query()] = None,
) -> Page[InvoiceSearchItem]:
    if date_from and date_to and date_from > date_to:
        raise AppError("INVALID_DATE_RANGE", "date_from must not be after date_to", 422)
    filters = search_repo.InvoiceFilters(
        invoice_number=invoice_number,
        supplier=supplier,
        customer=customer,
        document_name=document_name,
        date_from=date_from,
        date_to=date_to,
        status=status,
        currency=currency,
        requires_review=requires_review,
        document_id=document_id,
    )
    rows, total = search_repo.search_invoices(db, filters, offset=paging.offset, limit=paging.page_size)
    items = [
        InvoiceSearchItem(
            id=i.id,
            document_id=d.id,
            document_name=d.original_filename,
            document_status=d.status,
            invoice_number=i.invoice_number,
            invoice_date=i.invoice_date,
            supplier_name=i.supplier_name,
            customer_name=i.customer_name,
            total=i.total,
            currency=i.currency,
            requires_review=i.requires_review,
            page_start=i.page_start,
            page_end=i.page_end,
            sheet_name=i.sheet_name,
            row_start=i.row_start,
        )
        for i, d in rows
    ]
    return Page(items=items, total=total, page=paging.page, page_size=paging.page_size)


@router.get(
    "/semantic",
    response_model=SemanticSearchOut,
    responses={503: {"model": ErrorResponse, "description": "Semantic search turned off"}},
    summary="Semantic search over page chunks (local embeddings, pgvector)",
)
def search_semantic(
    db: DbDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
    store: VectorStoreDep,
    q: Annotated[str, Query(min_length=2, max_length=1000)],
    k: Annotated[int, Query(ge=1, le=200)] = 10,
    min_score: Annotated[float, Query(ge=-1, le=1)] = 0.0,
    document_id: Annotated[list[uuid.UUID] | None, Query(max_length=50)] = None,
) -> SemanticSearchOut:
    hits = semantic_search(db, q, settings, embedder, store, k=k, document_ids=document_id, min_score=min_score)
    return SemanticSearchOut(
        query=q,
        model=embedder.name,
        results=[
            SemanticHit(
                document_id=h.document_id,
                document_name=h.document_name,
                page_number=h.page_number,
                chunk_index=h.chunk_index,
                content=h.content,
                score=h.score,
            )
            for h in hits
        ],
    )
