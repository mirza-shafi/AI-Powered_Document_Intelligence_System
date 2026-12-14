"""Readiness against real services, and the Celery worker round trip."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

pytestmark = pytest.mark.e2e


def test_readiness_with_real_dependencies() -> None:
    r = TestClient(create_app()).get("/ready")
    assert r.status_code == 200, r.text
    assert r.json() == {
        "status": "ready",
        "checks": {"database": "ok", "pgvector": "ok", "queue": "ok", "storage": "ok"},
    }


def test_worker_executes_smoke_task() -> None:
    from app.workers.tasks import ping

    result = ping.delay()
    assert result.get(timeout=30) == "pong"
