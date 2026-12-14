from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class SnippetPart(BaseModel):
    text: str
    highlight: bool


class TextHitOut(BaseModel):
    document_id: uuid.UUID
    document_name: str
    file_type: str
    page_number: int
    sheet_name: str | None
    rank: float
    snippet: list[SnippetPart]


class InvoiceSearchItem(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    document_status: str
    invoice_number: str | None
    invoice_date: date | None
    supplier_name: str | None
    customer_name: str | None
    total: Decimal | None
    currency: str | None
    requires_review: bool
    page_start: int | None
    page_end: int | None
    sheet_name: str | None
    row_start: int | None


class SemanticHit(BaseModel):
    document_id: uuid.UUID
    document_name: str
    page_number: int
    chunk_index: int
    content: str
    score: float


class SemanticSearchOut(BaseModel):
    query: str
    model: str
    results: list[SemanticHit]
