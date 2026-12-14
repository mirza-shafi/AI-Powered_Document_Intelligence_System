import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, TimestampMixin, in_check
from app.models.enums import JOB_STATUSES, JOB_TYPES


class ProcessingJob(TimestampMixin, Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        CheckConstraint(in_check("job_type", JOB_TYPES), name="job_type"),
        CheckConstraint(in_check("status", JOB_STATUSES), name="status"),
        CheckConstraint("progress_pct >= 0 AND progress_pct <= 100", name="progress_range"),
        CheckConstraint("attempts >= 0 AND attempts <= max_attempts", name="attempts_range"),
        CheckConstraint(
            "llm_requests >= 0 AND llm_tokens_in >= 0 AND llm_tokens_out >= 0 "
            "AND llm_retries >= 0 AND llm_429_count >= 0",
            name="llm_counters_nonneg",
        ),
        Index("ix_processing_jobs_document_id", "document_id"),
        Index("ix_processing_jobs_status_heartbeat_at", "status", "heartbeat_at"),
        # At most one active job per idempotency key: blocks duplicate processing.
        Index(
            "uq_processing_jobs_active_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=text("status IN ('queued', 'processing')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    job_type: Mapped[str] = mapped_column(String(16), nullable=False, server_default="process")
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="queued")
    stage: Mapped[str | None] = mapped_column(String(32))
    progress_pct: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)  # sha256 + stage
    celery_task_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="3")
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    llm_requests: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    llm_tokens_in: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    llm_tokens_out: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    llm_retries: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    llm_429_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    # Updated by the worker while running; stale heartbeats mark stuck jobs after a restart.
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProcessingHistory(CreatedAtMixin, Base):
    """Append-only event log per document."""

    __tablename__ = "processing_history"
    __table_args__ = (
        Index("ix_processing_history_document_id_created_at", "document_id", "created_at"),
        Index("ix_processing_history_job_id", "job_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("processing_jobs.id", ondelete="SET NULL")
    )
    event: Mapped[str] = mapped_column(String(64), nullable=False)
    stage: Mapped[str | None] = mapped_column(String(32))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str | None] = mapped_column(String(20))
    message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
