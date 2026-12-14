"""Initial schema: pgvector extension, 11 tables, constraints, full-text and vector indexes.

Revision ID: 0001
Revises: 
Create Date: 2026-12-14 07:45:32.645160
"""
from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Needs superuser or CREATE privilege on the database (true for the Compose Postgres user).
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('documents',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('original_filename', sa.String(length=255), nullable=False),
    sa.Column('stored_path', sa.Text(), nullable=False),
    sa.Column('file_type', sa.String(length=8), nullable=False),
    sa.Column('mime_type', sa.String(length=127), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('duplicate_of_document_id', sa.UUID(), nullable=True),
    sa.Column('status', sa.String(length=20), server_default='queued', nullable=False),
    sa.Column('page_count', sa.Integer(), nullable=True),
    sa.Column('error_code', sa.String(length=64), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("file_type IN ('pdf', 'jpg', 'png', 'tiff', 'xlsx', 'xls', 'csv')", name=op.f('ck_documents_file_type')),
    sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name=op.f('ck_documents_sha256_hex')),
    sa.CheckConstraint("status IN ('queued', 'processing', 'completed', 'requires_review', 'failed')", name=op.f('ck_documents_status')),
    sa.CheckConstraint('page_count IS NULL OR page_count >= 0', name=op.f('ck_documents_page_count_nonneg')),
    sa.CheckConstraint('size_bytes >= 0', name=op.f('ck_documents_size_nonneg')),
    sa.ForeignKeyConstraint(['duplicate_of_document_id'], ['documents.id'], name=op.f('fk_documents_duplicate_of_document_id_documents'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_documents')),
    sa.UniqueConstraint('stored_path', name=op.f('uq_documents_stored_path'))
    )
    op.create_index('ix_documents_original_filename_lower', 'documents', [sa.literal_column('lower(original_filename)')], unique=False)
    op.create_index('ix_documents_sha256', 'documents', ['sha256'], unique=False)
    op.create_index('ix_documents_status_created_at', 'documents', ['status', 'created_at'], unique=False)
    op.create_table('document_embeddings',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('document_id', sa.UUID(), nullable=False),
    sa.Column('page_number', sa.Integer(), nullable=False),
    sa.Column('chunk_index', sa.Integer(), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=384), nullable=False),
    sa.Column('model_name', sa.String(length=128), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('chunk_index >= 0', name=op.f('ck_document_embeddings_chunk_index_nonneg')),
    sa.CheckConstraint('page_number >= 1', name=op.f('ck_document_embeddings_page_number_pos')),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_document_embeddings_document_id_documents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_document_embeddings')),
    sa.UniqueConstraint('document_id', 'model_name', 'page_number', 'chunk_index', name=op.f('uq_document_embeddings_document_id_model_name_page_number_chunk_index'))
    )
    op.create_index('ix_document_embeddings_embedding_hnsw', 'document_embeddings', ['embedding'], unique=False, postgresql_using='hnsw', postgresql_with={'m': 16, 'ef_construction': 64}, postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_table('document_pages',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('document_id', sa.UUID(), nullable=False),
    sa.Column('page_number', sa.Integer(), nullable=False),
    sa.Column('sheet_name', sa.String(length=255), nullable=True),
    sa.Column('method', sa.String(length=16), nullable=False),
    sa.Column('text', sa.Text(), nullable=True),
    sa.Column('char_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('ocr_confidence', sa.Numeric(precision=5, scale=4), nullable=True),
    sa.Column('duration_ms', sa.Integer(), nullable=True),
    sa.Column('error_code', sa.String(length=64), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('text_search', postgresql.TSVECTOR(), sa.Computed("to_tsvector('simple', coalesce(text, ''))", persisted=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("method IN ('digital', 'ocr', 'spreadsheet')", name=op.f('ck_document_pages_method')),
    sa.CheckConstraint('char_count >= 0', name=op.f('ck_document_pages_char_count_nonneg')),
    sa.CheckConstraint('duration_ms IS NULL OR duration_ms >= 0', name=op.f('ck_document_pages_duration_nonneg')),
    sa.CheckConstraint('ocr_confidence IS NULL OR (ocr_confidence >= 0 AND ocr_confidence <= 1)', name=op.f('ck_document_pages_ocr_confidence_range')),
    sa.CheckConstraint('page_number >= 1', name=op.f('ck_document_pages_page_number_pos')),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_document_pages_document_id_documents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_document_pages')),
    sa.UniqueConstraint('document_id', 'page_number', name=op.f('uq_document_pages_document_id_page_number'))
    )
    op.create_index('ix_document_pages_text_search', 'document_pages', ['text_search'], unique=False, postgresql_using='gin')
    op.create_table('invoices',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('document_id', sa.UUID(), nullable=False),
    sa.Column('sequence_in_document', sa.Integer(), server_default='1', nullable=False),
    sa.Column('page_start', sa.Integer(), nullable=True),
    sa.Column('page_end', sa.Integer(), nullable=True),
    sa.Column('sheet_name', sa.String(length=255), nullable=True),
    sa.Column('row_start', sa.Integer(), nullable=True),
    sa.Column('row_end', sa.Integer(), nullable=True),
    sa.Column('invoice_number', sa.String(length=128), nullable=True),
    sa.Column('invoice_number_normalized', sa.String(length=128), nullable=True),
    sa.Column('invoice_date', sa.Date(), nullable=True),
    sa.Column('supplier_name', sa.String(length=255), nullable=True),
    sa.Column('supplier_name_normalized', sa.String(length=255), nullable=True),
    sa.Column('customer_name', sa.String(length=255), nullable=True),
    sa.Column('subtotal', sa.Numeric(precision=18, scale=4), nullable=True),
    sa.Column('tax', sa.Numeric(precision=18, scale=4), nullable=True),
    sa.Column('total', sa.Numeric(precision=18, scale=4), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=True),
    sa.Column('field_evidence', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('raw_extraction', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('extraction_method', sa.String(length=32), nullable=True),
    sa.Column('llm_model', sa.String(length=128), nullable=True),
    sa.Column('prompt_version', sa.String(length=32), nullable=True),
    sa.Column('duplicate_key', sa.String(length=512), nullable=True),
    sa.Column('requires_review', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency IS NULL OR currency ~ '^[A-Z]{3}$'", name=op.f('ck_invoices_currency_iso')),
    sa.CheckConstraint('page_end IS NULL OR page_start IS NULL OR page_end >= page_start', name=op.f('ck_invoices_page_range')),
    sa.CheckConstraint('page_start IS NULL OR page_start >= 1', name=op.f('ck_invoices_page_start_pos')),
    sa.CheckConstraint('row_end IS NULL OR row_start IS NULL OR row_end >= row_start', name=op.f('ck_invoices_row_range')),
    sa.CheckConstraint('version >= 1', name=op.f('ck_invoices_version_pos')),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_invoices_document_id_documents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_invoices'))
    )
    op.create_index('ix_invoices_currency', 'invoices', ['currency'], unique=False)
    op.create_index('ix_invoices_customer_name_lower', 'invoices', [sa.literal_column('lower(customer_name)')], unique=False)
    op.create_index('ix_invoices_document_id', 'invoices', ['document_id'], unique=False)
    op.create_index('ix_invoices_duplicate_key', 'invoices', ['duplicate_key'], unique=False)
    op.create_index('ix_invoices_invoice_date', 'invoices', ['invoice_date'], unique=False)
    op.create_index('ix_invoices_invoice_number_normalized', 'invoices', ['invoice_number_normalized'], unique=False)
    op.create_index('ix_invoices_requires_review', 'invoices', ['requires_review'], unique=False, postgresql_where=sa.text('requires_review'))
    op.create_index('ix_invoices_supplier_name_normalized', 'invoices', ['supplier_name_normalized'], unique=False)
    op.create_table('processing_jobs',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('document_id', sa.UUID(), nullable=False),
    sa.Column('job_type', sa.String(length=16), server_default='process', nullable=False),
    sa.Column('status', sa.String(length=20), server_default='queued', nullable=False),
    sa.Column('stage', sa.String(length=32), nullable=True),
    sa.Column('progress_pct', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('idempotency_key', sa.String(length=128), nullable=False),
    sa.Column('celery_task_id', sa.String(length=64), nullable=True),
    sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
    sa.Column('max_attempts', sa.Integer(), server_default='3', nullable=False),
    sa.Column('error_code', sa.String(length=64), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('llm_requests', sa.Integer(), server_default='0', nullable=False),
    sa.Column('llm_tokens_in', sa.Integer(), server_default='0', nullable=False),
    sa.Column('llm_tokens_out', sa.Integer(), server_default='0', nullable=False),
    sa.Column('llm_retries', sa.Integer(), server_default='0', nullable=False),
    sa.Column('llm_429_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('heartbeat_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("job_type IN ('process', 'reprocess', 'revalidate')", name=op.f('ck_processing_jobs_job_type')),
    sa.CheckConstraint("status IN ('queued', 'processing', 'completed', 'requires_review', 'failed')", name=op.f('ck_processing_jobs_status')),
    sa.CheckConstraint('attempts >= 0 AND attempts <= max_attempts', name=op.f('ck_processing_jobs_attempts_range')),
    sa.CheckConstraint('llm_requests >= 0 AND llm_tokens_in >= 0 AND llm_tokens_out >= 0 AND llm_retries >= 0 AND llm_429_count >= 0', name=op.f('ck_processing_jobs_llm_counters_nonneg')),
    sa.CheckConstraint('progress_pct >= 0 AND progress_pct <= 100', name=op.f('ck_processing_jobs_progress_range')),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_processing_jobs_document_id_documents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_processing_jobs')),
    sa.UniqueConstraint('celery_task_id', name=op.f('uq_processing_jobs_celery_task_id'))
    )
    op.create_index('ix_processing_jobs_document_id', 'processing_jobs', ['document_id'], unique=False)
    op.create_index('ix_processing_jobs_status_heartbeat_at', 'processing_jobs', ['status', 'heartbeat_at'], unique=False)
    op.create_index('uq_processing_jobs_active_idempotency_key', 'processing_jobs', ['idempotency_key'], unique=True, postgresql_where=sa.text("status IN ('queued', 'processing')"))
    op.create_table('verification_runs',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='queued', nullable=False),
    sa.Column('left_document_id', sa.UUID(), nullable=False),
    sa.Column('right_document_id', sa.UUID(), nullable=False),
    sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('summary', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('pdf_pdf', 'pdf_spreadsheet')", name=op.f('ck_verification_runs_kind')),
    sa.CheckConstraint("status IN ('queued', 'processing', 'completed', 'failed')", name=op.f('ck_verification_runs_status')),
    sa.CheckConstraint('left_document_id <> right_document_id', name=op.f('ck_verification_runs_distinct_documents')),
    sa.ForeignKeyConstraint(['left_document_id'], ['documents.id'], name=op.f('fk_verification_runs_left_document_id_documents'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['right_document_id'], ['documents.id'], name=op.f('fk_verification_runs_right_document_id_documents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_verification_runs'))
    )
    op.create_index('ix_verification_runs_left_document_id', 'verification_runs', ['left_document_id'], unique=False)
    op.create_index('ix_verification_runs_right_document_id', 'verification_runs', ['right_document_id'], unique=False)
    op.create_table('invoice_line_items',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('invoice_id', sa.UUID(), nullable=False),
    sa.Column('line_number', sa.Integer(), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('quantity', sa.Numeric(precision=18, scale=4), nullable=True),
    sa.Column('unit_price', sa.Numeric(precision=18, scale=4), nullable=True),
    sa.Column('amount', sa.Numeric(precision=18, scale=4), nullable=True),
    sa.Column('source_page', sa.Integer(), nullable=True),
    sa.Column('source_sheet', sa.String(length=255), nullable=True),
    sa.Column('source_row', sa.Integer(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('line_number >= 1', name=op.f('ck_invoice_line_items_line_number_pos')),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], name=op.f('fk_invoice_line_items_invoice_id_invoices'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_invoice_line_items')),
    sa.UniqueConstraint('invoice_id', 'line_number', name=op.f('uq_invoice_line_items_invoice_id_line_number'))
    )
    op.create_table('processing_history',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('document_id', sa.UUID(), nullable=False),
    sa.Column('job_id', sa.UUID(), nullable=True),
    sa.Column('event', sa.String(length=64), nullable=False),
    sa.Column('stage', sa.String(length=32), nullable=True),
    sa.Column('from_status', sa.String(length=20), nullable=True),
    sa.Column('to_status', sa.String(length=20), nullable=True),
    sa.Column('message', sa.Text(), nullable=True),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_processing_history_document_id_documents'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['job_id'], ['processing_jobs.id'], name=op.f('fk_processing_history_job_id_processing_jobs'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_processing_history'))
    )
    op.create_index('ix_processing_history_document_id_created_at', 'processing_history', ['document_id', 'created_at'], unique=False)
    op.create_index('ix_processing_history_job_id', 'processing_history', ['job_id'], unique=False)
    op.create_table('verification_results',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('run_id', sa.UUID(), nullable=False),
    sa.Column('outcome', sa.String(length=20), nullable=False),
    sa.Column('left_invoice_id', sa.UUID(), nullable=True),
    sa.Column('right_invoice_id', sa.UUID(), nullable=True),
    sa.Column('score', sa.Numeric(precision=5, scale=4), nullable=True),
    sa.Column('score_breakdown', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('discrepancies', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('left_ref', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('right_ref', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('requires_review', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("outcome IN ('matched', 'needs_review', 'unmatched_left', 'unmatched_right', 'duplicate_left', 'duplicate_right')", name=op.f('ck_verification_results_outcome')),
    sa.CheckConstraint('left_invoice_id IS NOT NULL OR right_invoice_id IS NOT NULL', name=op.f('ck_verification_results_has_side')),
    sa.CheckConstraint('score IS NULL OR (score >= 0 AND score <= 1)', name=op.f('ck_verification_results_score_range')),
    sa.ForeignKeyConstraint(['left_invoice_id'], ['invoices.id'], name=op.f('fk_verification_results_left_invoice_id_invoices'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['right_invoice_id'], ['invoices.id'], name=op.f('fk_verification_results_right_invoice_id_invoices'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['run_id'], ['verification_runs.id'], name=op.f('fk_verification_results_run_id_verification_runs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_verification_results'))
    )
    op.create_index('ix_verification_results_run_id_outcome', 'verification_results', ['run_id', 'outcome'], unique=False)
    op.create_table('correction_history',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('invoice_id', sa.UUID(), nullable=False),
    sa.Column('line_item_id', sa.BigInteger(), nullable=True),
    sa.Column('field_name', sa.String(length=64), nullable=False),
    sa.Column('old_value', sa.Text(), nullable=True),
    sa.Column('new_value', sa.Text(), nullable=True),
    sa.Column('corrected_by', sa.String(length=128), nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('invoice_version', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], name=op.f('fk_correction_history_invoice_id_invoices'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['line_item_id'], ['invoice_line_items.id'], name=op.f('fk_correction_history_line_item_id_invoice_line_items'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_correction_history'))
    )
    op.create_index('ix_correction_history_invoice_id_created_at', 'correction_history', ['invoice_id', 'created_at'], unique=False)
    op.create_table('validation_errors',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('document_id', sa.UUID(), nullable=False),
    sa.Column('invoice_id', sa.UUID(), nullable=False),
    sa.Column('line_item_id', sa.BigInteger(), nullable=True),
    sa.Column('rule_code', sa.String(length=64), nullable=False),
    sa.Column('severity', sa.String(length=10), nullable=False),
    sa.Column('field', sa.String(length=64), nullable=True),
    sa.Column('expected', sa.Text(), nullable=True),
    sa.Column('actual', sa.Text(), nullable=True),
    sa.Column('message', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("severity IN ('error', 'warning', 'info')", name=op.f('ck_validation_errors_severity')),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_validation_errors_document_id_documents'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], name=op.f('fk_validation_errors_invoice_id_invoices'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['line_item_id'], ['invoice_line_items.id'], name=op.f('fk_validation_errors_line_item_id_invoice_line_items'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_validation_errors'))
    )
    op.create_index('ix_validation_errors_document_id_severity', 'validation_errors', ['document_id', 'severity'], unique=False)
    op.create_index('ix_validation_errors_invoice_id', 'validation_errors', ['invoice_id'], unique=False)
    op.create_index('ix_validation_errors_rule_code', 'validation_errors', ['rule_code'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_validation_errors_rule_code', table_name='validation_errors')
    op.drop_index('ix_validation_errors_invoice_id', table_name='validation_errors')
    op.drop_index('ix_validation_errors_document_id_severity', table_name='validation_errors')
    op.drop_table('validation_errors')
    op.drop_index('ix_correction_history_invoice_id_created_at', table_name='correction_history')
    op.drop_table('correction_history')
    op.drop_index('ix_verification_results_run_id_outcome', table_name='verification_results')
    op.drop_table('verification_results')
    op.drop_index('ix_processing_history_job_id', table_name='processing_history')
    op.drop_index('ix_processing_history_document_id_created_at', table_name='processing_history')
    op.drop_table('processing_history')
    op.drop_table('invoice_line_items')
    op.drop_index('ix_verification_runs_right_document_id', table_name='verification_runs')
    op.drop_index('ix_verification_runs_left_document_id', table_name='verification_runs')
    op.drop_table('verification_runs')
    op.drop_index('uq_processing_jobs_active_idempotency_key', table_name='processing_jobs', postgresql_where=sa.text("status IN ('queued', 'processing')"))
    op.drop_index('ix_processing_jobs_status_heartbeat_at', table_name='processing_jobs')
    op.drop_index('ix_processing_jobs_document_id', table_name='processing_jobs')
    op.drop_table('processing_jobs')
    op.drop_index('ix_invoices_supplier_name_normalized', table_name='invoices')
    op.drop_index('ix_invoices_requires_review', table_name='invoices', postgresql_where=sa.text('requires_review'))
    op.drop_index('ix_invoices_invoice_number_normalized', table_name='invoices')
    op.drop_index('ix_invoices_invoice_date', table_name='invoices')
    op.drop_index('ix_invoices_duplicate_key', table_name='invoices')
    op.drop_index('ix_invoices_document_id', table_name='invoices')
    op.drop_index('ix_invoices_customer_name_lower', table_name='invoices')
    op.drop_index('ix_invoices_currency', table_name='invoices')
    op.drop_table('invoices')
    op.drop_index('ix_document_pages_text_search', table_name='document_pages', postgresql_using='gin')
    op.drop_table('document_pages')
    op.drop_index('ix_document_embeddings_embedding_hnsw', table_name='document_embeddings', postgresql_using='hnsw', postgresql_with={'m': 16, 'ef_construction': 64}, postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.drop_table('document_embeddings')
    op.drop_index('ix_documents_status_created_at', table_name='documents')
    op.drop_index('ix_documents_sha256', table_name='documents')
    op.drop_index('ix_documents_original_filename_lower', table_name='documents')
    op.drop_table('documents')
    op.execute("DROP EXTENSION IF EXISTS vector")
