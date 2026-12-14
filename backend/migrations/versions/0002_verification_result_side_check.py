"""Verification results: a side may be kept by its frozen reference after the invoice is deleted.

Reprocessing replaces a document's invoices. The result FKs are ON DELETE SET NULL so earlier runs
survive with their frozen left_ref/right_ref (ADR-036), but the old check required an invoice id,
so reprocessing a document that had a one-sided result (unmatched or duplicate) failed.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "has_side"  # the naming convention expands it to ck_verification_results_has_side
OLD = "left_invoice_id IS NOT NULL OR right_invoice_id IS NOT NULL"
NEW = "left_invoice_id IS NOT NULL OR right_invoice_id IS NOT NULL OR left_ref IS NOT NULL OR right_ref IS NOT NULL"


def upgrade() -> None:
    op.drop_constraint(NAME, "verification_results", type_="check")
    op.create_check_constraint(NAME, "verification_results", NEW)


def downgrade() -> None:
    # Rows that now rely on a frozen reference alone would violate the old rule; they are removed first.
    op.execute("DELETE FROM verification_results WHERE left_invoice_id IS NULL AND right_invoice_id IS NULL")
    op.drop_constraint(NAME, "verification_results", type_="check")
    op.create_check_constraint(NAME, "verification_results", OLD)
