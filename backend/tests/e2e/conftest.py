"""E2E fixtures: real PostgreSQL and Valkey from the Compose stack. Never SQLite."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings

BACKEND_ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]


def alembic_config(database_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = database_url
    return cfg


@pytest.fixture(scope="session")
def main_engine() -> Iterator[Engine]:
    engine = create_engine(get_settings().database_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture
def disposable_db_url() -> Iterator[str]:
    """Creates an empty, uniquely named database and drops it afterwards.

    The main application database is never migrated up or down by tests.
    """
    base: URL = make_url(get_settings().database_url)
    name = f"docintel_test_{uuid.uuid4().hex[:12]}"
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))  # name is generated above, not user input
    try:
        yield base.set(database=name).render_as_string(hide_password=False)
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def migrated_session(disposable_db_url: str) -> Iterator[Session]:
    """A session on a freshly migrated disposable database."""
    from alembic import command

    command.upgrade(alembic_config(disposable_db_url), "head")
    engine = create_engine(disposable_db_url)
    session = Session(engine, expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


class FailingOcr:
    """OCR stand-in for API tests: the documents used there have no image pages."""

    name = "none"

    def recognize(self, image: bytes):  # pragma: no cover - only hit if a test is wrong
        raise AssertionError("OCR was not expected in this test")

    recognize_array = recognize


class ApiHarness:
    """TestClient on a migrated disposable database. Jobs are dispatched to a list, not to Celery;
    tests run them with run(), which calls the same pipeline the worker task calls."""

    def __init__(self, session_factory, settings, client, dispatched) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.client = client
        self.dispatched: list[str] = dispatched
        self.provider = None

    def run(self, job_id: str, provider=None, cache=None, provider_factory=None, embedder=None, timeout_errors=()):
        from app.services.extraction.cache import MemoryCache
        from app.services.pipeline import PipelineDeps, run_job
        from app.services.search.vector_store import PgVectorStore

        deps = PipelineDeps(
            FailingOcr(),
            cache or MemoryCache(),
            provider_factory or (lambda: provider),
            embedder=embedder,
            vector_store=PgVectorStore(),
            timeout_errors=timeout_errors,
        )
        with self.session_factory() as s:
            return run_job(s, uuid.UUID(job_id), self.settings, deps)

    def upload(self, *files: tuple[str, bytes, str]):
        return self.client.post("/api/v1/documents", files=[("files", f) for f in files])


@pytest.fixture
def api(migrated_session: Session, tmp_path) -> Iterator[ApiHarness]:
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    from app.api.deps import get_dispatcher
    from app.core.config import Settings
    from app.core.db import get_db
    from app.main import create_app

    settings = Settings(
        upload_dir=str(tmp_path / "uploads"),
        max_upload_mb=1,
        max_files_per_upload=3,
        job_max_attempts=2,
        cors_origins=["http://localhost:3000"],
        embedding_warmup=False,
    )
    factory = sessionmaker(bind=migrated_session.get_bind(), expire_on_commit=False)
    dispatched: list[str] = []

    def db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    def dispatcher(job_id: str) -> str:
        dispatched.append(job_id)
        return f"test-{len(dispatched)}"

    app = create_app(settings)
    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_dispatcher] = lambda: dispatcher
    with TestClient(app, raise_server_exceptions=False) as client:
        yield ApiHarness(factory, settings, client, dispatched)
