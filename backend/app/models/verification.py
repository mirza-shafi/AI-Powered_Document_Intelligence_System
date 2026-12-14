import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, in_check
from app.models.enums import VERIFICATION_KINDS, VERIFICATION_OUTCOMES, VERIFICATION_RUN_STATUSES


class VerificationRun(CreatedAtMixin, Base):
    """One cross-verification request: left document (PDF) vs right document (PDF or spreadsheet)."""

    __tablename__ = "verification_runs"
    __table_args__ = (
        CheckConstraint(in_check("kind", VERIFICATION_KINDS), name="kind"),
        CheckConstraint(in_check("status", VERIFICATION_RUN_STATUSES), name="status"),
        CheckConstraint("left_document_id <> right_document_id", name="distinct_documents"),
        Index("ix_verification_runs_left_document_id", "left_document_id"),
        Index("ix_verification_runs_right_document_id", "right_document_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="queued")
    left_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    right_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # weights/thresholds used
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # counts per outcome
    error_message: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VerificationResult(CreatedAtMixin, Base):
    __tablename__ = "verification_results"
    __table_args__ = (
        CheckConstraint(in_check("outcome", VERIFICATION_OUTCOMES), name="outcome"),
        CheckConstraint("score IS NULL OR (score >= 0 AND score <= 1)", name="score_range"),
        # A side is kept by its invoice or, after the invoice was replaced by a reprocess, by its frozen ref.
        CheckConstraint(
            "left_invoice_id IS NOT NULL OR right_invoice_id IS NOT NULL"
            " OR left_ref IS NOT NULL OR right_ref IS NOT NULL",
            name="has_side",
        ),
        Index("ix_verification_results_run_id_outcome", "run_id", "outcome"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False
    )
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    left_invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="SET NULL")
    )
    right_invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="SET NULL")
    )
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    score_breakdown: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    discrepancies: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    # Source refs frozen at run time: {document_id, page | sheet + row}.
    left_ref: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    right_ref: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    requires_review: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
