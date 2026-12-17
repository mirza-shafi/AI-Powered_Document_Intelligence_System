"""Trigram indexes for the "contains" filters.

Invoice-number, supplier, customer and document-name filters use ILIKE '%x%', which the B-tree
indexes from 0001 cannot serve, so every filtered list scanned the table (audit finding API-7).
pg_trgm GIN indexes serve ILIKE with a leading wildcard.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEXES = (
    ("ix_invoices_invoice_number_normalized_trgm", "invoices", "invoice_number_normalized"),
    ("ix_invoices_supplier_name_normalized_trgm", "invoices", "supplier_name_normalized"),
    ("ix_invoices_customer_name_trgm", "invoices", "customer_name"),
    ("ix_documents_original_filename_trgm", "documents", "original_filename"),
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    for name, table, column in INDEXES:
        op.create_index(name, table, [column], postgresql_using="gin", postgresql_ops={column: "gin_trgm_ops"})


def downgrade() -> None:
    for name, table, _ in INDEXES:
        op.drop_index(name, table_name=table)
    # pg_trgm is left installed: other objects in the database may use it.
