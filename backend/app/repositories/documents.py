"""Database access for documents and their pages. Services call these; routers never touch the session."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentPage
from app.services.document_processing.file_validation import StoredFile
from app.services.document_processing.types import PageResult


def create_document(session: Session, stored: StoredFile) -> Document:
    """Insert a document row. Identical bytes uploaded before are linked via duplicate_of_document_id."""
    first = session.scalar(
        select(Document.id).where(Document.sha256 == stored.sha256).order_by(Document.created_at).limit(1)
    )
    doc = Document(
        original_filename=stored.original_filename,
        stored_path=stored.stored_path,
        file_type=stored.file_type,
        mime_type=stored.mime_type,
        size_bytes=stored.size_bytes,
        sha256=stored.sha256,
        duplicate_of_document_id=first,
    )
    session.add(doc)
    session.flush()
    return doc


def get_document(session: Session, document_id: uuid.UUID) -> Document | None:
    return session.get(Document, document_id)


def delete_pages(session: Session, document_id: uuid.UUID) -> None:
    """Reprocessing replaces pages as a set."""
    session.execute(delete(DocumentPage).where(DocumentPage.document_id == document_id))


def add_pages(session: Session, document_id: uuid.UUID, pages: Iterable[PageResult]) -> int:
    count = 0
    for page in pages:
        session.add(
            DocumentPage(
                document_id=document_id,
                page_number=page.page_number,
                sheet_name=page.sheet_name,
                method=page.method,
                # PostgreSQL text cannot hold NUL; some PDF text layers contain it.
                text=page.text.replace("\x00", "") or None,
                char_count=page.char_count,
                ocr_confidence=page.ocr_confidence,
                duration_ms=page.duration_ms,
                error_code=page.error_code,
                error_message=page.error_message,
            )
        )
        count += 1
    session.flush()
    return count


def list_page_texts(session: Session, document_id: uuid.UUID) -> list[tuple[int, str]]:
    rows = session.execute(
        select(DocumentPage.page_number, DocumentPage.text)
        .where(DocumentPage.document_id == document_id)
        .order_by(DocumentPage.page_number)
    )
    return [(n, t or "") for n, t in rows]
