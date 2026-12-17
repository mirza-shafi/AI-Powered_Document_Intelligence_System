"""Run text extraction for one stored document and persist per-page metadata in batches.

Job orchestration (Celery task, job states, progress, retries) wraps this in a later phase.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Document
from app.repositories import documents as repo
from app.services.document_processing.errors import ProcessingError
from app.services.document_processing.file_validation import resolve_stored_path
from app.services.document_processing.ocr import OcrEngine
from app.services.document_processing.pipeline import extract_pages
from app.services.document_processing.spreadsheet import SheetTable

log = logging.getLogger(__name__)


@dataclass(slots=True)
class ExtractionSummary:
    pages: int = 0
    ocr_pages: int = 0
    digital_pages: int = 0
    spreadsheet_pages: int = 0
    failed_pages: int = 0
    duration_ms: int = 0
    tables: list[SheetTable] = field(default_factory=list)  # spreadsheets only, for column mapping


def process_document_text(
    session: Session,
    document: Document,
    settings: Settings,
    ocr_engine: OcrEngine,
    on_page: Callable[[int], None] | None = None,
) -> ExtractionSummary:
    """Extract and persist pages. Commits every PDF_BATCH_SIZE pages so memory and transactions stay bounded.

    Raises ProcessingError for document-level failures after recording the code on the document.
    """
    started = time.perf_counter()
    summary = ExtractionSummary()
    path: Path = resolve_stored_path(settings.upload_dir, document.stored_path)
    repo.delete_pages(session, document.id)
    buffer = []
    try:
        for page in extract_pages(path, document.file_type, settings, ocr_engine):
            summary.pages += 1
            summary.failed_pages += page.error_code is not None
            if page.method == "ocr":
                summary.ocr_pages += 1
            elif page.method == "digital":
                summary.digital_pages += 1
            else:
                summary.spreadsheet_pages += 1
                if page.table is not None:
                    summary.tables.append(page.table)
            buffer.append(page)
            if len(buffer) >= settings.pdf_batch_size:
                repo.add_pages(session, document.id, buffer)
                session.commit()
                buffer.clear()
            if on_page:
                on_page(summary.pages)
        repo.add_pages(session, document.id, buffer)
    except ProcessingError as exc:
        session.rollback()
        repo.delete_pages(session, document.id)  # no half-processed documents: earlier batches were committed
        document.error_code, document.error_message = exc.code.value, exc.message
        session.commit()
        log.warning("document failed", extra={"document_id": str(document.id), "error_code": exc.code.value})
        raise
    except Exception:
        # Unexpected failure (the pipeline reports INTERNAL_ERROR or retries): still no half-processed document.
        session.rollback()
        repo.delete_pages(session, document.id)
        session.commit()
        raise
    document.page_count = summary.pages
    document.error_code = document.error_message = None
    session.commit()
    summary.duration_ms = int((time.perf_counter() - started) * 1000)
    log.info(
        "document text extracted",
        extra={
            "document_id": str(document.id),
            "pages": summary.pages,
            "ocr_pages": summary.ocr_pages,
            "failed_pages": summary.failed_pages,
            "duration_ms": summary.duration_ms,
        },
    )
    return summary
