"""Processing-job lifecycle: enqueue, claim, history, stuck-job recovery.

State lives in PostgreSQL (processing_jobs), not in the broker:
  queued -> processing -> completed | requires_review | failed
  processing -> queued        (transient failure with attempts left, or stuck-job recovery)
Duplicate processing is blocked twice: a partial unique index allows one active job per idempotency
key, and a worker only runs a job it can atomically move from queued to processing.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Document, ProcessingHistory, ProcessingJob

log = logging.getLogger(__name__)

ACTIVE_STATUSES = ("queued", "processing")
TASK_NAME = "documents.process"

# Sends a job id to the worker; returns the broker task id. Overridden in tests.
Dispatcher = Callable[[str], str | None]


def celery_dispatcher(job_id: str) -> str | None:
    from app.workers.celery_app import celery_app

    return celery_app.send_task(TASK_NAME, args=[job_id]).id


def now() -> datetime:
    return datetime.now(UTC)


def idempotency_key(document: Document) -> str:
    """Content hash + document + stage: one active pipeline run per document."""
    return f"{document.sha256}:{document.id}:pipeline"


def add_history(
    session: Session,
    document_id: uuid.UUID,
    event: str,
    *,
    job_id: uuid.UUID | None = None,
    stage: str | None = None,
    from_status: str | None = None,
    to_status: str | None = None,
    message: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        ProcessingHistory(
            document_id=document_id,
            job_id=job_id,
            event=event,
            stage=stage,
            from_status=from_status,
            to_status=to_status,
            message=message,
            details=details,
        )
    )


def active_job(session: Session, document_id: uuid.UUID) -> ProcessingJob | None:
    return session.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id, ProcessingJob.status.in_(ACTIVE_STATUSES))
        .limit(1)
    )


def latest_job(session: Session, document_id: uuid.UUID) -> ProcessingJob | None:
    return session.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(ProcessingJob.created_at.desc())
        .limit(1)
    )


@dataclass(slots=True)
class EnqueueResult:
    job: ProcessingJob
    created: bool


def enqueue(
    session: Session, document: Document, settings: Settings, dispatcher: Dispatcher, job_type: str = "process"
) -> EnqueueResult:
    """Create a queued job and send it to the worker, or return the job that is already active."""
    existing = active_job(session, document.id)
    if existing is not None:
        return EnqueueResult(existing, created=False)
    job = ProcessingJob(
        document_id=document.id,
        job_type=job_type,
        status="queued",
        stage="queued",
        idempotency_key=idempotency_key(document),
        max_attempts=settings.job_max_attempts,
    )
    try:
        with session.begin_nested():
            session.add(job)
    except IntegrityError:
        # A concurrent request created the active job first.
        found = active_job(session, document.id)
        if found is None:
            raise
        return EnqueueResult(found, created=False)
    previous = document.status
    document.status = "queued"
    document.error_code = document.error_message = None
    add_history(
        session,
        document.id,
        "job_queued",
        job_id=job.id,
        from_status=previous,
        to_status="queued",
        details={"job_type": job_type},
    )
    session.commit()
    _dispatch(session, job, dispatcher)
    return EnqueueResult(job, created=True)


def _dispatch(session: Session, job: ProcessingJob, dispatcher: Dispatcher) -> None:
    """Send after commit so the worker always finds the row. A broker outage leaves the job queued;
    the recovery sweep re-sends it."""
    try:
        task_id = dispatcher(str(job.id))
    except Exception:
        log.exception("job dispatch failed; left queued for the recovery sweep", extra={"job_id": str(job.id)})
        return
    if task_id:
        job.celery_task_id = task_id
        session.commit()


def claim(session: Session, job_id: uuid.UUID) -> ProcessingJob | None:
    """Atomically move queued -> processing. Returns None if another worker has it or it is finished."""
    claimed = session.execute(
        update(ProcessingJob)
        .where(
            ProcessingJob.id == job_id,
            ProcessingJob.status == "queued",
            ProcessingJob.attempts < ProcessingJob.max_attempts,
        )
        .values(
            status="processing",
            attempts=ProcessingJob.attempts + 1,
            started_at=now(),
            heartbeat_at=now(),
            stage="starting",
            error_code=None,
            error_message=None,
        )
        .returning(ProcessingJob.id)
    ).first()
    session.commit()
    if claimed is None:
        return None
    return session.get(ProcessingJob, job_id, populate_existing=True)


class JobSuperseded(Exception):
    """This worker no longer owns the job: the sweep re-queued or failed it, or a newer attempt runs it."""


def ensure_owner(session: Session, job_id: uuid.UUID, attempt: int) -> None:
    """Fence a worker's write. Locks the job row until the caller commits, so the stuck-job sweep
    (SKIP LOCKED) cannot re-queue it in between; raises JobSuperseded if the attempt was taken away."""
    row = session.execute(
        select(ProcessingJob.status, ProcessingJob.attempts).where(ProcessingJob.id == job_id).with_for_update()
    ).first()
    if row is None or row.status != "processing" or row.attempts != attempt:
        session.rollback()
        raise JobSuperseded(str(job_id))


def heartbeat(session: Session, job: ProcessingJob, attempt: int, progress: int | None = None) -> None:
    """Commit a heartbeat (and optionally progress) while the worker still owns the attempt."""
    ensure_owner(session, job.id, attempt)
    job.heartbeat_at = now()
    if progress is not None:
        job.progress_pct = progress
    session.commit()


def finish(
    session: Session,
    job: ProcessingJob,
    document: Document,
    status: str,
    *,
    error_code: str | None = None,
    error_message: str | None = None,
    details: dict[str, Any] | None = None,
    attempt: int | None = None,
) -> None:
    """`attempt` is given by workers: the write is then fenced (see ensure_owner)."""
    if attempt is not None:
        ensure_owner(session, job.id, attempt)
    previous = document.status
    job.status = status
    job.stage = "done" if status != "failed" else job.stage
    job.finished_at = now()
    job.heartbeat_at = now()
    job.error_code, job.error_message = error_code, error_message
    if status != "failed":
        job.progress_pct = 100
    document.status = status
    document.error_code, document.error_message = error_code, error_message
    add_history(
        session,
        document.id,
        f"job_{status}",
        job_id=job.id,
        stage=job.stage,
        from_status=previous,
        to_status=status,
        message=error_message,
        details=details,
    )
    session.commit()


def requeue(
    session: Session,
    job: ProcessingJob,
    document: Document,
    reason: str,
    code: str | None = None,
    *,
    attempt: int | None = None,
) -> None:
    if attempt is not None:
        ensure_owner(session, job.id, attempt)
    previous = document.status
    job.status = "queued"
    job.error_code, job.error_message = code, reason
    document.status = "queued"
    add_history(
        session,
        document.id,
        "job_retry_scheduled",
        job_id=job.id,
        stage=job.stage,
        from_status=previous,
        to_status="queued",
        message=reason,
        details={"attempt": job.attempts, "max_attempts": job.max_attempts},
    )
    session.commit()


@dataclass(slots=True)
class RecoveryReport:
    requeued: int = 0
    failed: int = 0
    redispatched: int = 0


def recover_stuck_jobs(session: Session, settings: Settings, dispatcher: Dispatcher) -> RecoveryReport:
    """Run at worker start and periodically.

    - processing with a stale heartbeat (worker died): back to queued if attempts remain, else failed;
    - queued but untouched for the same period (message lost, broker was down): sent again.
    SKIP LOCKED keeps two sweeps from handling the same row.
    """
    report = RecoveryReport()
    cutoff = now() - timedelta(seconds=settings.job_stale_after_seconds)
    stuck = session.scalars(
        select(ProcessingJob)
        .where(
            ProcessingJob.status == "processing",
            or_(ProcessingJob.heartbeat_at < cutoff, ProcessingJob.heartbeat_at.is_(None)),
        )
        .with_for_update(skip_locked=True)
    ).all()
    to_dispatch: list[ProcessingJob] = []
    for job in stuck:
        document = session.get(Document, job.document_id)
        if document is None:
            continue
        if job.attempts < job.max_attempts:
            requeue(session, job, document, "Worker stopped while processing; job re-queued", "STUCK_JOB")
            to_dispatch.append(job)
            report.requeued += 1
        else:
            finish(
                session,
                job,
                document,
                "failed",
                error_code="STUCK_JOB",
                error_message="Processing stopped repeatedly; no attempts left",
            )
            report.failed += 1
    lost = session.scalars(
        select(ProcessingJob)
        .where(ProcessingJob.status == "queued", ProcessingJob.updated_at < cutoff)
        .with_for_update(skip_locked=True)
    ).all()
    session.commit()
    for job in to_dispatch + list(lost):
        job.updated_at = now()  # restart the clock so the next sweep does not resend immediately
        _dispatch(session, job, dispatcher)
        session.commit()
        report.redispatched += job in lost
    if report.requeued or report.failed or report.redispatched:
        log.warning(
            "job recovery",
            extra={"requeued": report.requeued, "failed": report.failed, "redispatched": report.redispatched},
        )
    return report
