"""E2E fixtures: real PostgreSQL and Valkey from the Compose stack. Never SQLite."""

import uuid
from collections.abc import Iterator

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine, make_url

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
