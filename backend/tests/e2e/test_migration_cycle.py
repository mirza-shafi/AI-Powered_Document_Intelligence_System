"""Upgrade, schema parity, constraints, downgrade and re-upgrade on a disposable database."""

import uuid

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.models import Base
from tests.e2e.conftest import alembic_config
from tests.e2e.test_database import REQUIRED_TABLES

pytestmark = pytest.mark.e2e


def _tables(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_upgrade_matches_models_and_constraints_hold(disposable_db_url: str) -> None:
    command.upgrade(alembic_config(disposable_db_url), "head")
    engine = create_engine(disposable_db_url)
    try:
        with engine.connect() as conn:
            # Schema parity: models and migration describe the same schema.
            diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
            assert diff == [], diff

        with engine.begin() as conn:
            doc_id = uuid.uuid4()
            conn.execute(
                text(
                    "INSERT INTO documents"
                    " (id, original_filename, stored_path, file_type, mime_type, size_bytes, sha256) "
                    "VALUES (:id, 'synthetic.pdf', :p, 'pdf', 'application/pdf', 10, :h)"
                ),
                {"id": doc_id, "p": f"uploads/{doc_id}.pdf", "h": "a" * 64},
            )
            conn.execute(
                text(
                    "INSERT INTO document_pages (document_id, page_number, method, text, char_count) "
                    "VALUES (:d, 1, 'digital', 'Invoice INV-001 from Acme Supplies', 34)"
                ),
                {"d": doc_id},
            )
            hit = conn.execute(
                text("SELECT count(*) FROM document_pages WHERE text_search @@ plainto_tsquery('simple', 'inv-001')")
            ).scalar_one()
            assert hit == 1
            vec = "[" + ",".join(["0.1"] * 384) + "]"
            conn.execute(
                text(
                    "INSERT INTO document_embeddings"
                    " (document_id, page_number, chunk_index, content, embedding, model_name) "
                    "VALUES (:d, 1, 0, 'chunk', CAST(:v AS vector), 'all-MiniLM-L6-v2')"
                ),
                {"d": doc_id, "v": vec},
            )
            dist = conn.execute(
                text("SELECT embedding <=> CAST(:v AS vector) FROM document_embeddings"), {"v": vec}
            ).scalar_one()
            assert dist == pytest.approx(0.0, abs=1e-6)

        bad_rows = [
            (
                "INSERT INTO documents (original_filename, stored_path, file_type, mime_type, size_bytes, sha256) "
                "VALUES ('x.exe', 'u/x', 'exe', 'x', 1, :h)"
            ),
            (
                "INSERT INTO documents (original_filename, stored_path, file_type, mime_type, size_bytes, sha256) "
                "VALUES ('x.pdf', 'u/y', 'pdf', 'x', 1, 'not-a-hash')"
            ),
            ("INSERT INTO invoices (document_id, currency) VALUES ((SELECT id FROM documents LIMIT 1), 'usd')"),
            (
                "INSERT INTO invoices (document_id, page_start, page_end) "
                "VALUES ((SELECT id FROM documents LIMIT 1), 3, 2)"
            ),
        ]
        for sql in bad_rows:
            with pytest.raises(IntegrityError), engine.begin() as conn:
                conn.execute(text(sql), {"h": "b" * 64})
    finally:
        engine.dispose()


def test_downgrade_and_reupgrade(disposable_db_url: str) -> None:
    cfg = alembic_config(disposable_db_url)
    command.upgrade(cfg, "head")
    assert REQUIRED_TABLES <= _tables(disposable_db_url)

    command.downgrade(cfg, "base")
    assert _tables(disposable_db_url) <= {"alembic_version"}
    engine = create_engine(disposable_db_url)
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")).scalar_one() == 0
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")
    assert REQUIRED_TABLES <= _tables(disposable_db_url)
