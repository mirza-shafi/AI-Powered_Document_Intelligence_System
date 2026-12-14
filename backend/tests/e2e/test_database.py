"""Checks against the migrated application database (read-only)."""

import pytest
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from tests.e2e.conftest import alembic_config

pytestmark = pytest.mark.e2e

REQUIRED_TABLES = {
    "documents",
    "document_pages",
    "invoices",
    "invoice_line_items",
    "validation_errors",
    "processing_jobs",
    "processing_history",
    "correction_history",
    "document_embeddings",
    "verification_runs",
    "verification_results",
}


def test_database_connectivity(main_engine: Engine) -> None:
    with main_engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1


def test_pgvector_extension_installed(main_engine: Engine) -> None:
    with main_engine.connect() as conn:
        version = conn.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar_one()
    assert version


def test_database_is_at_migration_head(main_engine: Engine) -> None:
    head = ScriptDirectory.from_config(alembic_config("unused")).get_current_head()
    with main_engine.connect() as conn:
        current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert current == head


def test_required_tables_exist(main_engine: Engine) -> None:
    assert REQUIRED_TABLES <= set(inspect(main_engine).get_table_names())


def test_embedding_column_is_vector_384(main_engine: Engine) -> None:
    with main_engine.connect() as conn:
        coltype = conn.execute(
            text(
                "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                "WHERE attrelid = 'document_embeddings'::regclass AND attname = 'embedding'"
            )
        ).scalar_one()
    assert coltype == "vector(384)"


def test_search_indexes_exist(main_engine: Engine) -> None:
    with main_engine.connect() as conn:
        rows = dict(
            conn.execute(
                text(
                    "SELECT i.relname, am.amname FROM pg_index x "
                    "JOIN pg_class i ON i.oid = x.indexrelid JOIN pg_am am ON am.oid = i.relam "
                    "WHERE i.relname IN ('ix_document_pages_text_search', 'ix_document_embeddings_embedding_hnsw')"
                )
            ).all()
        )
    assert rows == {"ix_document_pages_text_search": "gin", "ix_document_embeddings_embedding_hnsw": "hnsw"}
