import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, TimestampMixin, in_check
from app.models.enums import SEVERITIES

# NUMERIC(18,4): exact decimal, room for 3-decimal currencies and fractional unit prices.
Money = Numeric(18, 4)


class Invoice(TimestampMixin, Base):
    """One invoice found in a document. A document may hold many; one may span pages."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("page_start IS NULL OR page_start >= 1", name="page_start_pos"),
        CheckConstraint("page_end IS NULL OR page_start IS NULL OR page_end >= page_start", name="page_range"),
        CheckConstraint("row_end IS NULL OR row_start IS NULL OR row_end >= row_start", name="row_range"),
        CheckConstraint("currency IS NULL OR currency ~ '^[A-Z]{3}$'", name="currency_iso"),
        CheckConstraint("version >= 1", name="version_pos"),
        Index("ix_invoices_document_id", "document_id"),
        Index("ix_invoices_invoice_number_normalized", "invoice_number_normalized"),
        Index("ix_invoices_supplier_name_normalized", "supplier_name_normalized"),
        Index("ix_invoices_customer_name_lower", text("lower(customer_name)")),
        Index("ix_invoices_invoice_date", "invoice_date"),
        Index("ix_invoices_currency", "currency"),
        # Trigram indexes serve the "contains" filters (ILIKE '%x%'), which B-trees cannot (migration 0004).
        Index(
            "ix_invoices_invoice_number_normalized_trgm",
            "invoice_number_normalized",
            postgresql_using="gin",
            postgresql_ops={"invoice_number_normalized": "gin_trgm_ops"},
        ),
        Index(
            "ix_invoices_supplier_name_normalized_trgm",
            "supplier_name_normalized",
            postgresql_using="gin",
            postgresql_ops={"supplier_name_normalized": "gin_trgm_ops"},
        ),
        Index(
            "ix_invoices_customer_name_trgm",
            "customer_name",
            postgresql_using="gin",
            postgresql_ops={"customer_name": "gin_trgm_ops"},
        ),
        Index("ix_invoices_duplicate_key", "duplicate_key"),
        Index("ix_invoices_requires_review", "requires_review", postgresql_where=text("requires_review")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    sequence_in_document: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    # Source location: pages for PDFs/images, sheet + rows for spreadsheets.
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    sheet_name: Mapped[str | None] = mapped_column(String(255))
    row_start: Mapped[int | None] = mapped_column(Integer)
    row_end: Mapped[int | None] = mapped_column(Integer)

    # Extracted fields: all nullable, because missing or uncertain values are stored as NULL, not guessed.
    invoice_number: Mapped[str | None] = mapped_column(String(128))
    invoice_number_normalized: Mapped[str | None] = mapped_column(String(128))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    supplier_name: Mapped[str | None] = mapped_column(String(255))
    supplier_name_normalized: Mapped[str | None] = mapped_column(String(255))
    customer_name: Mapped[str | None] = mapped_column(String(255))
    subtotal: Mapped[Decimal | None] = mapped_column(Money)
    tax: Mapped[Decimal | None] = mapped_column(Money)
    total: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str | None] = mapped_column(String(3))

    field_evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # {field: {page, snippet}}
    raw_extraction: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    extraction_method: Mapped[str | None] = mapped_column(String(32))  # llm | column_mapping
    llm_model: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    duplicate_key: Mapped[str | None] = mapped_column(String(512))
    requires_review: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    # Incremented on each manual correction; used for optimistic concurrency.
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")


class InvoiceLineItem(TimestampMixin, Base):
    __tablename__ = "invoice_line_items"
    __table_args__ = (
        UniqueConstraint("invoice_id", "line_number"),
        CheckConstraint("line_number >= 1", name="line_number_pos"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    unit_price: Mapped[Decimal | None] = mapped_column(Money)
    amount: Mapped[Decimal | None] = mapped_column(Money)
    source_page: Mapped[int | None] = mapped_column(Integer)
    source_sheet: Mapped[str | None] = mapped_column(String(255))
    source_row: Mapped[int | None] = mapped_column(Integer)


class ValidationError(CreatedAtMixin, Base):
    """Result of one deterministic rule. Replaced as a set on each revalidation."""

    __tablename__ = "validation_errors"
    __table_args__ = (
        CheckConstraint(in_check("severity", SEVERITIES), name="severity"),
        Index("ix_validation_errors_invoice_id", "invoice_id"),
        Index("ix_validation_errors_document_id_severity", "document_id", "severity"),
        Index("ix_validation_errors_rule_code", "rule_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    line_item_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("invoice_line_items.id", ondelete="SET NULL")
    )
    rule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(10), nullable=False)
    field: Mapped[str | None] = mapped_column(String(64))
    expected: Mapped[str | None] = mapped_column(Text)
    actual: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text, nullable=False)


class CorrectionHistory(CreatedAtMixin, Base):
    __tablename__ = "correction_history"
    __table_args__ = (
        Index("ix_correction_history_invoice_id_created_at", "invoice_id", "created_at"),
        Index("ix_correction_history_document_id_created_at", "document_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    # The audit trail outlives the invoice: a forced reprocess replaces invoices, and their corrections stay
    # attached to the document (invoice_id becomes NULL; invoice_number keeps the number at correction time).
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="SET NULL")
    )
    invoice_number: Mapped[str | None] = mapped_column(String(128))
    line_item_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("invoice_line_items.id", ondelete="SET NULL")
    )
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    # No auth in scope: free-text label supplied by the client, not an identity.
    corrected_by: Mapped[str | None] = mapped_column(String(128))
    reason: Mapped[str | None] = mapped_column(Text)
    invoice_version: Mapped[int] = mapped_column(Integer, nullable=False)
