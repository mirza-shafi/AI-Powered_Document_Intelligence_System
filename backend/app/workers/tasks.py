"""Celery tasks. Tasks carry only a job id; all state is read from and written to PostgreSQL."""

from __future__ import annotations

import logging
import uuid

from celery.signals import worker_ready

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.workers.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="system.ping")
def ping() -> str:
    """Smoke test: proves the worker consumes from the broker and writes results."""
    return "pong"


def _deps():
    from celery.exceptions import SoftTimeLimitExceeded

    from app.services.document_processing.rapidocr_engine import get_ocr_engine
    from app.services.extraction.cache import ValkeyCache
    from app.services.extraction.llm import GroqProvider
    from app.services.pipeline import PipelineDeps
    from app.services.search.embedder import get_embedder
    from app.services.search.vector_store import PgVectorStore

    settings = get_settings()
    return PipelineDeps(
        ocr_engine=get_ocr_engine(settings.ocr_engine),
        cache=ValkeyCache(settings.valkey_url),
        provider_factory=lambda: GroqProvider(settings) if settings.groq_configured else None,
        embedder=get_embedder(settings.embedding_model, settings.embedding_batch_size),
        vector_store=PgVectorStore(),
        timeout_errors=(SoftTimeLimitExceeded,),
    )


@celery_app.task(name="documents.process", bind=True, max_retries=None, ignore_result=True)
def process_document(self, job_id: str) -> str:
    """Run the pipeline for one job. Retries are bounded by processing_jobs.max_attempts, not by Celery."""
    from app.services.pipeline import run_job

    try:
        jid = uuid.UUID(job_id)
    except ValueError:
        log.warning("ignoring task with invalid job id")
        return "invalid"
    with get_sessionmaker()() as session:
        outcome = run_job(session, jid, get_settings(), _deps())
    if outcome.status == "retry" and outcome.retry_in is not None:
        raise self.retry(countdown=outcome.retry_in)
    return outcome.status


@celery_app.task(name="jobs.recover", ignore_result=True)
def recover_jobs() -> dict:
    from app.services.jobs import celery_dispatcher, recover_stuck_jobs

    with get_sessionmaker()() as session:
        report = recover_stuck_jobs(session, get_settings(), celery_dispatcher)
    return {"requeued": report.requeued, "failed": report.failed, "redispatched": report.redispatched}


@worker_ready.connect
def _recover_on_start(**_: object) -> None:
    """After a restart, pick up jobs the previous worker left behind."""
    try:
        recover_jobs.delay()
    except Exception:
        log.exception("could not schedule startup job recovery")
