"""Readiness checks against real dependencies. Failures are logged, never returned in detail."""

import logging
import os
import tempfile

import redis
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_engine
from app.schemas.health import CheckStatus, ReadinessChecks

logger = logging.getLogger(__name__)


def check_database() -> tuple[CheckStatus, CheckStatus]:
    """Returns (database, pgvector) status."""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            has_vector = conn.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            ).scalar_one_or_none()
        return "ok", ("ok" if has_vector else "fail")
    except Exception as exc:  # noqa: BLE001 - any failure means "not ready"
        logger.warning("readiness_db_failed", extra={"error_type": type(exc).__name__})
        return "fail", "fail"


def check_queue() -> CheckStatus:
    try:
        client = redis.Redis.from_url(
            get_settings().valkey_url, socket_connect_timeout=2, socket_timeout=2
        )
        try:
            return "ok" if client.ping() else "fail"
        finally:
            client.close()
    except Exception as exc:  # noqa: BLE001
        logger.warning("readiness_queue_failed", extra={"error_type": type(exc).__name__})
        return "fail"


def check_storage() -> CheckStatus:
    """The upload dir must exist and be writable by the current (non-root) user."""
    upload_dir = get_settings().upload_dir
    try:
        os.makedirs(upload_dir, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=upload_dir, prefix=".ready-", delete=True) as fh:
            fh.write(b"ok")
        return "ok"
    except OSError as exc:
        logger.warning("readiness_storage_failed", extra={"error_type": type(exc).__name__})
        return "fail"


def readiness() -> ReadinessChecks:
    db, vector = check_database()
    return ReadinessChecks(database=db, pgvector=vector, queue=check_queue(), storage=check_storage())
