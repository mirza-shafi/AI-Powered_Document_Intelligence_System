"""Correction history survives a forced reprocess.

Reprocessing replaces a document's invoices. correction_history.invoice_id was ON DELETE CASCADE, so
every field-level correction disappeared with them (audit finding API-2). Rows now belong to the
document; invoice_id becomes NULL when the invoice is replaced, and invoice_number keeps the number
the invoice had when it was corrected.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

T = "correction_history"
INVOICE_FK = "fk_correction_history_invoice_id_invoices"
DOCUMENT_FK = "fk_correction_history_document_id_documents"
DOCUMENT_IX = "ix_correction_history_document_id_created_at"


def upgrade() -> None:
    op.add_column(T, sa.Column("document_id", sa.UUID(), nullable=True))
    op.add_column(T, sa.Column("invoice_number", sa.String(length=128), nullable=True))
    op.execute(
        "UPDATE correction_history c SET document_id = i.document_id, invoice_number = i.invoice_number "
        "FROM invoices i WHERE i.id = c.invoice_id"
    )
    op.alter_column(T, "document_id", nullable=False)
    op.create_foreign_key(DOCUMENT_FK, T, "documents", ["document_id"], ["id"], ondelete="CASCADE")
    op.create_index(DOCUMENT_IX, T, ["document_id", "created_at"], unique=False)
    op.drop_constraint(INVOICE_FK, T, type_="foreignkey")
    op.alter_column(T, "invoice_id", nullable=True)
    op.create_foreign_key(INVOICE_FK, T, "invoices", ["invoice_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    # Rows detached from their invoice cannot satisfy the old NOT NULL foreign key; they are dropped,
    # which is what the old CASCADE would have done.
    op.execute("DELETE FROM correction_history WHERE invoice_id IS NULL")
    op.drop_constraint(INVOICE_FK, T, type_="foreignkey")
    op.alter_column(T, "invoice_id", nullable=False)
    op.create_foreign_key(INVOICE_FK, T, "invoices", ["invoice_id"], ["id"], ondelete="CASCADE")
    op.drop_index(DOCUMENT_IX, table_name=T)
    op.drop_constraint(DOCUMENT_FK, T, type_="foreignkey")
    op.drop_column(T, "invoice_number")
    op.drop_column(T, "document_id")
