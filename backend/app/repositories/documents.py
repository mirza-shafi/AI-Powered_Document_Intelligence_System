"""Database access for documents and their pages. Services call these; routers never touch the session."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    Document,
    DocumentEmbedding,
    DocumentPage,
    Invoice,
    ProcessingHistory,
    ProcessingJob,
    ValidationError,
    VerificationRun,
)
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


# --- read queries for the API -----------------------------------------------------------------


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_documents(
    session: Session,
    *,
    status: str | None,
    file_type: str | None,
    filename: str | None,
    offset: int,
    limit: int,
) -> tuple[list[Document], int]:
    query = select(Document)
    if status:
        query = query.where(Document.status == status)
    if file_type:
        query = query.where(Document.file_type == file_type)
    if filename:
        query = query.where(Document.original_filename.ilike(f"%{_escape_like(filename)}%", escape="\\"))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(query.order_by(Document.created_at.desc(), Document.id).offset(offset).limit(limit)).all()
    return list(rows), total


def list_pages(session: Session, document_id: uuid.UUID) -> list[DocumentPage]:
    return list(
        session.scalars(
            select(DocumentPage).where(DocumentPage.document_id == document_id).order_by(DocumentPage.page_number)
        )
    )


def get_page(session: Session, document_id: uuid.UUID, page_number: int) -> DocumentPage | None:
    return session.scalar(
        select(DocumentPage).where(DocumentPage.document_id == document_id, DocumentPage.page_number == page_number)
    )


def document_counts(session: Session, document_id: uuid.UUID) -> tuple[int, int, int]:
    """(invoices, invoices requiring review, validation errors)."""
    invoices, review = session.execute(
        select(func.count(Invoice.id), func.count(Invoice.id).filter(Invoice.requires_review)).where(
            Invoice.document_id == document_id
        )
    ).one()
    errors = session.scalar(select(func.count(ValidationError.id)).where(ValidationError.document_id == document_id))
    return invoices, review, errors or 0


def list_history(
    session: Session, document_id: uuid.UUID, offset: int, limit: int
) -> tuple[list[ProcessingHistory], int]:
    base = select(ProcessingHistory).where(ProcessingHistory.document_id == document_id)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.scalars(
        base.order_by(ProcessingHistory.created_at, ProcessingHistory.id).offset(offset).limit(limit)
    )
    return list(rows), total


def list_all_history(
    session: Session, *, offset: int, limit: int, event: str | None = None, document_id: uuid.UUID | None = None
) -> tuple[list[tuple[ProcessingHistory, str]], int]:
    """Processing history across all documents, newest first."""
    base = select(ProcessingHistory, Document.original_filename).join(
        Document, Document.id == ProcessingHistory.document_id
    )
    if event:
        base = base.where(ProcessingHistory.event == event)
    if document_id:
        base = base.where(ProcessingHistory.document_id == document_id)
    total = session.scalar(select(func.count()).select_from(base.with_only_columns(ProcessingHistory.id).subquery()))
    rows = session.execute(
        base.order_by(ProcessingHistory.created_at.desc(), ProcessingHistory.id.desc()).offset(offset).limit(limit)
    )
    return [(h, n) for h, n in rows], total or 0


def list_jobs(
    session: Session, *, status: str | None, document_id: uuid.UUID | None, offset: int, limit: int
) -> tuple[list[tuple[ProcessingJob, str]], int]:
    query = select(ProcessingJob, Document.original_filename).join(Document, Document.id == ProcessingJob.document_id)
    if status:
        query = query.where(ProcessingJob.status == status)
    if document_id:
        query = query.where(ProcessingJob.document_id == document_id)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(
        query.order_by(ProcessingJob.created_at.desc(), ProcessingJob.id).offset(offset).limit(limit)
    )
    return [(job, name) for job, name in rows], total


def dashboard_stats(session: Session) -> dict:
    def grouped(column, model) -> list[dict]:
        return [
            {"status": k, "count": v}
            for k, v in session.execute(
                select(column, func.count()).select_from(model).group_by(column).order_by(column)
            )
        ]

    llm = session.execute(
        select(
            func.coalesce(func.sum(ProcessingJob.llm_requests), 0),
            func.coalesce(func.sum(ProcessingJob.llm_tokens_in), 0),
            func.coalesce(func.sum(ProcessingJob.llm_tokens_out), 0),
            func.coalesce(func.sum(ProcessingJob.llm_429_count), 0),
        )
    ).one()
    rules = session.execute(
        select(ValidationError.rule_code, ValidationError.severity, func.count())
        .group_by(ValidationError.rule_code, ValidationError.severity)
        .order_by(func.count().desc(), ValidationError.rule_code)
    )
    return {
        "documents_total": session.scalar(select(func.count(Document.id))) or 0,
        "documents_by_status": grouped(Document.status, Document),
        "pages_total": session.scalar(select(func.count(DocumentPage.id))) or 0,
        "pages_by_method": grouped(DocumentPage.method, DocumentPage),
        "invoices_total": session.scalar(select(func.count(Invoice.id))) or 0,
        "invoices_requiring_review": session.scalar(select(func.count(Invoice.id)).where(Invoice.requires_review)) or 0,
        "validation_errors_by_rule": [{"rule_code": r, "severity": s, "count": c} for r, s, c in rules],
        "active_jobs": session.scalar(
            select(func.count(ProcessingJob.id)).where(ProcessingJob.status.in_(("queued", "processing")))
        )
        or 0,
        "failed_jobs": session.scalar(select(func.count(ProcessingJob.id)).where(ProcessingJob.status == "failed"))
        or 0,
        "llm_requests": llm[0],
        "llm_tokens_in": llm[1],
        "llm_tokens_out": llm[2],
        "llm_429_count": llm[3],
        "verification_runs": session.scalar(select(func.count(VerificationRun.id))) or 0,
        "embedded_chunks": session.scalar(select(func.count(DocumentEmbedding.id))) or 0,
    }
