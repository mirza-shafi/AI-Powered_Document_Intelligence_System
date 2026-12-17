"""The document pipeline a worker runs for one job: text -> extraction -> validation.

Progress: text extraction 5-60% (by page when the page count is known), extraction 60-90%,
validation 90%, search indexing 95%. Heartbeats are written with every committed page batch and after
every invoice unit sent to the LLM.
Ownership: every stage commit and the final status write are fenced on (job id, attempt, status =
processing). If the stuck-job sweep re-queued the job, or a newer attempt owns it, this worker stops
without writing (outcome "superseded").
Retry policy:
  - corrupt / encrypted / unsupported input (ProcessingError): failed, no retry;
  - database or queue outage, or invoice units that failed with a transient LLM error:
    back to queued while attempts remain (LLM results already obtained are cached, so a retry
    only re-sends the failed units);
  - anything unexpected: failed with INTERNAL_ERROR; details go to the server log only.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

import redis
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Document, ProcessingJob
from app.repositories import documents as doc_repo
from app.repositories.invoices import replace_invoices
from app.services import jobs
from app.services.document_processing.errors import ProcessingError
from app.services.document_processing.file_validation import resolve_stored_path
from app.services.document_processing.ocr import OcrEngine
from app.services.document_processing.pdf import pdf_page_count, pdf_was_repaired
from app.services.document_processing.service import process_document_text
from app.services.extraction.cache import LlmCache
from app.services.extraction.llm import LlmProvider, LlmUsage
from app.services.extraction.service import extract_from_pages, extract_from_tables
from app.services.search.embedder import Embedder
from app.services.search.service import index_document
from app.services.search.vector_store import VectorStore
from app.services.validation.service import validate_document

log = logging.getLogger(__name__)

TRANSIENT_LLM_CODES = {"LLM_RATE_LIMITED", "LLM_TIMEOUT", "LLM_UNAVAILABLE"}
TRANSIENT_ERRORS = (OperationalError, redis.exceptions.ConnectionError, redis.exceptions.TimeoutError)


@dataclass(slots=True)
class JobOutcome:
    status: str  # skipped | superseded | completed | requires_review | failed | retry
    retry_in: int | None = None
    details: dict = field(default_factory=dict)


@dataclass(slots=True)
class PipelineDeps:
    ocr_engine: OcrEngine
    cache: LlmCache
    provider_factory: Callable[[], LlmProvider | None]
    # Semantic-search indexing; skipped when either is None or EMBEDDINGS_ENABLED is false.
    embedder: Embedder | None = None
    vector_store: VectorStore | None = None
    # Exceptions that mean "the run took too long" (Celery's SoftTimeLimitExceeded in the worker).
    # The job fails with PROCESSING_TIMEOUT and is not retried: the same file would time out again.
    timeout_errors: tuple[type[BaseException], ...] = ()


def _record_usage(job: ProcessingJob, usage: LlmUsage) -> None:
    job.llm_requests += usage.requests
    job.llm_tokens_in += usage.tokens_in
    job.llm_tokens_out += usage.tokens_out
    job.llm_retries += usage.retries
    job.llm_429_count += usage.rate_limited


def _stage(session: Session, job: ProcessingJob, document: Document, stage: str, progress: int, attempt: int) -> None:
    jobs.ensure_owner(session, job.id, attempt)
    job.stage = stage
    job.progress_pct = progress
    job.heartbeat_at = jobs.now()
    jobs.add_history(session, document.id, "stage_started", job_id=job.id, stage=stage)
    session.commit()


def run_job(session: Session, job_id: uuid.UUID, settings: Settings, deps: PipelineDeps) -> JobOutcome:
    job = jobs.claim(session, job_id)
    if job is None:
        log.info("job not claimable; skipped", extra={"job_id": str(job_id)})
        return JobOutcome("skipped")
    document = session.get(Document, job.document_id)
    if document is None:  # the FK makes this impossible; fail the job rather than crash the worker
        log.error("job has no document", extra={"job_id": str(job_id)})
        job.status, job.error_code, job.finished_at = "failed", "INTERNAL_ERROR", jobs.now()
        session.commit()
        return JobOutcome("failed", details={"error_code": "INTERNAL_ERROR"})
    previous = document.status
    document.status = "processing"
    jobs.add_history(
        session,
        document.id,
        "job_started",
        job_id=job.id,
        from_status=previous,
        to_status="processing",
        details={"attempt": job.attempts},
    )
    session.commit()
    attempt = job.attempts  # kept as a plain int: a rollback reloads job.attempts from the database

    try:
        return _run_owned(session, job, document, settings, deps, attempt)
    except jobs.JobSuperseded:
        session.rollback()
        log.warning("job taken over by another attempt; stopped", extra={"job_id": str(job_id), "attempt": attempt})
        return JobOutcome("superseded", details={"attempt": attempt})


def _run_owned(
    session: Session, job: ProcessingJob, document: Document, settings: Settings, deps: PipelineDeps, attempt: int
) -> JobOutcome:
    try:
        return _run_stages(session, job, document, settings, deps, attempt)
    except jobs.JobSuperseded:
        raise
    except deps.timeout_errors:
        log.warning("job hit the time limit", extra={"job_id": str(job.id)})
        session.rollback()
        jobs.finish(
            session,
            job,
            document,
            "failed",
            error_code="PROCESSING_TIMEOUT",
            error_message="Processing took longer than the allowed time",
            attempt=attempt,
        )
        return JobOutcome("failed", details={"error_code": "PROCESSING_TIMEOUT"})
    except ProcessingError as exc:
        session.rollback()
        jobs.finish(
            session,
            job,
            document,
            "failed",
            error_code=exc.code.value,
            error_message=exc.message,
            attempt=attempt,
        )
        return JobOutcome("failed", details={"error_code": exc.code.value})
    except TRANSIENT_ERRORS:
        log.exception("transient failure in job", extra={"job_id": str(job.id)})
        session.rollback()
        return _retry_or_fail(
            session, job, document, settings, "INFRA_UNAVAILABLE", "Database or queue was unavailable", attempt
        )
    except Exception:
        log.exception("job failed unexpectedly", extra={"job_id": str(job.id)})
        session.rollback()
        jobs.finish(
            session,
            job,
            document,
            "failed",
            error_code="INTERNAL_ERROR",
            error_message="Processing failed unexpectedly",
            attempt=attempt,
        )
        return JobOutcome("failed", details={"error_code": "INTERNAL_ERROR"})


def _retry_or_fail(
    session: Session,
    job: ProcessingJob,
    document: Document,
    settings: Settings,
    code: str,
    message: str,
    attempt: int,
) -> JobOutcome:
    session.refresh(job)
    session.refresh(document)
    if job.attempts < job.max_attempts:
        jobs.requeue(session, job, document, message, code, attempt=attempt)
        return JobOutcome("retry", retry_in=settings.job_retry_delay_seconds, details={"error_code": code})
    jobs.finish(
        session,
        job,
        document,
        "failed",
        error_code=code,
        error_message=message + "; no attempts left",
        attempt=attempt,
    )
    return JobOutcome("failed", details={"error_code": code})


def _index(
    session: Session,
    job: ProcessingJob,
    document: Document,
    settings: Settings,
    embedder: Embedder,
    store: VectorStore,
    attempt: int,
) -> None:
    _stage(session, job, document, "index", 95, attempt)

    def on_batch(done: int, total: int) -> None:
        job.heartbeat_at = jobs.now()

    try:
        summary = index_document(session, document.id, settings, embedder, store, on_batch=on_batch)
        jobs.ensure_owner(session, job.id, attempt)
        session.commit()
        jobs.add_history(
            session,
            document.id,
            "stage_completed",
            job_id=job.id,
            stage="index",
            details={"chunks": summary.chunks, "pages": summary.pages, "model": embedder.name},
        )
    except (*TRANSIENT_ERRORS, jobs.JobSuperseded):
        raise
    except Exception:
        log.exception("search indexing failed", extra={"job_id": str(job.id)})
        session.rollback()
        jobs.add_history(
            session,
            document.id,
            "stage_failed",
            job_id=job.id,
            stage="index",
            message="Semantic search index could not be built; keyword search still works",
            details={"error_code": "INDEX_FAILED"},
        )
    session.commit()


def _run_stages(
    session: Session, job: ProcessingJob, document: Document, settings: Settings, deps: PipelineDeps, attempt: int
) -> JobOutcome:
    # --- 1. text extraction -------------------------------------------------------------------
    _stage(session, job, document, "extract_text", 5, attempt)
    total_pages = None
    repaired = False
    if document.file_type == "pdf":
        pdf_path = resolve_stored_path(settings.upload_dir, document.stored_path)
        total_pages = pdf_page_count(pdf_path)
        repaired = pdf_was_repaired(pdf_path)

    def on_page(done: int) -> None:
        job.heartbeat_at = jobs.now()
        if total_pages:
            job.progress_pct = 5 + int(55 * min(done, total_pages) / total_pages)

    summary = process_document_text(session, document, settings, deps.ocr_engine, on_page=on_page)
    jobs.add_history(
        session,
        document.id,
        "stage_completed",
        job_id=job.id,
        stage="extract_text",
        details={
            "pages": summary.pages,
            "ocr_pages": summary.ocr_pages,
            "digital_pages": summary.digital_pages,
            "failed_pages": summary.failed_pages,
            "duration_ms": summary.duration_ms,
            "repaired_file": repaired,
        },
    )

    # --- 2. invoice extraction ----------------------------------------------------------------
    _stage(session, job, document, "extract_invoices", 60, attempt)
    provider = deps.provider_factory()
    usage = LlmUsage()

    def on_unit(done: int, total: int) -> None:
        # One LLM call can take minutes under rate limits: commit a fenced heartbeat after each unit so the
        # stuck-job sweep never re-queues a job that is still working, and a superseded worker stops here.
        jobs.heartbeat(session, job, attempt, 60 + int(29 * done / total) if total else None)

    if document.file_type in ("xlsx", "xls", "csv"):
        tables = [(i + 1, t) for i, t in enumerate(summary.tables)]
        extraction = extract_from_tables(tables, provider, deps.cache, settings, usage, on_unit=on_unit)
    else:
        pages = doc_repo.list_page_texts(session, document.id)
        extraction = extract_from_pages(pages, provider, deps.cache, settings, usage, on_unit=on_unit)
    jobs.ensure_owner(session, job.id, attempt)
    _record_usage(job, usage)
    failed_codes = [o.error_code for o in extraction.outcomes if o.error_code]
    replace_invoices(session, document.id, extraction.outcomes, settings.duplicate_key_fields)
    jobs.add_history(
        session,
        document.id,
        "stage_completed",
        job_id=job.id,
        stage="extract_invoices",
        details={
            "units": len(extraction.outcomes),
            "failed_units": len(failed_codes),
            "failed_codes": sorted(set(failed_codes)),
            "llm_requests": usage.requests,
            "llm_cache_hits": usage.cache_hits,
            "llm_tokens_in": usage.tokens_in,
            "llm_tokens_out": usage.tokens_out,
            "llm_429": usage.rate_limited,
        },
    )
    session.commit()

    if any(c in TRANSIENT_LLM_CODES for c in failed_codes) and job.attempts < job.max_attempts:
        jobs.requeue(
            session,
            job,
            document,
            "Some invoices hit a temporary LLM error; retrying",
            sorted(set(failed_codes) & TRANSIENT_LLM_CODES)[0],
            attempt=attempt,
        )
        return JobOutcome(
            "retry", retry_in=settings.job_retry_delay_seconds, details={"failed_units": len(failed_codes)}
        )

    # --- 3. validation ------------------------------------------------------------------------
    _stage(session, job, document, "validate", 90, attempt)
    result = validate_document(session, document.id, settings)
    details = {
        "invoices": result.invoices,
        "requiring_review": result.requiring_review,
        "errors": result.errors,
        "warnings": result.warnings,
        "failed_units": len(failed_codes),
    }
    jobs.add_history(session, document.id, "stage_completed", job_id=job.id, stage="validate", details=details)
    session.commit()

    # --- 4. semantic-search index (failure does not fail the document) ---------------------------
    if settings.embeddings_enabled and deps.embedder is not None and deps.vector_store is not None:
        _index(session, job, document, settings, deps.embedder, deps.vector_store, attempt)
    elif deps.vector_store is not None:
        deps.vector_store.delete_document(session, document.id)  # no stale chunks from an earlier run
        session.commit()

    reasons = []
    if repaired:
        reasons.append("The PDF file was damaged and had to be repaired; some content may be missing")
    if failed_codes:
        reasons.append(
            f"{len(failed_codes)} invoice(s) could not be extracted ({', '.join(sorted(set(failed_codes)))})"
        )
    if result.invoices == 0 and not failed_codes:
        reasons.append("No invoices were found in this document")
    final = "requires_review" if (result.requiring_review or reasons) else "completed"
    jobs.finish(
        session, job, document, final, error_message="; ".join(reasons) or None, details=details, attempt=attempt
    )
    return JobOutcome(final, details=details)
