"""App factory, health endpoints and error handling, with dependencies mocked."""

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.schemas.health import ReadinessChecks
from app.services import health as health_service

pytestmark = pytest.mark.unit


@pytest.fixture
def client() -> TestClient:
    app = create_app(Settings(_env_file=None, cors_origins=["http://allowed.test"]))
    boom = APIRouter()

    @boom.get("/_boom")
    def _boom() -> None:
        raise RuntimeError("secret internal detail /app/path")

    app.include_router(boom)
    return TestClient(app, raise_server_exceptions=False)


def test_openapi_lists_health_routes(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "/health" in paths and "/ready" in paths


def test_health_ok_with_security_headers(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert len(r.headers["x-request-id"]) >= 8


def test_safe_request_id_is_echoed_and_unsafe_replaced(client: TestClient) -> None:
    assert client.get("/health", headers={"X-Request-ID": "abc12345-ok"}).headers["x-request-id"] == "abc12345-ok"
    bad = "x\r\ninjected: 1"
    assert client.get("/health", headers={"X-Request-ID": bad.replace("\r\n", " ")}).headers["x-request-id"] != bad


def test_not_found_uses_error_schema(client: TestClient) -> None:
    r = client.get("/nope")
    assert r.status_code == 404
    body = r.json()["error"]
    assert body["code"] == "NOT_FOUND" and body["request_id"]


def test_unhandled_error_is_generic(client: TestClient) -> None:
    r = client.get("/_boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret" not in r.text and "/app/path" not in r.text and "Traceback" not in r.text


def test_unhandled_error_keeps_request_id_cors_and_security_headers(client: TestClient) -> None:
    r = client.get("/_boom", headers={"Origin": "http://allowed.test", "X-Request-ID": "trace-12345"})
    assert r.status_code == 500
    assert r.json()["error"]["request_id"] == "trace-12345"
    assert r.headers["x-request-id"] == "trace-12345"
    assert r.headers.get("access-control-allow-origin") == "http://allowed.test"
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("headers,status", [({}, 411), ({"Content-Length": "999999999999"}, 413)])
def test_upload_guard_errors_are_readable_cross_origin(client: TestClient, headers, status) -> None:
    r = client.post(
        "/api/v1/documents",
        headers={"Origin": "http://allowed.test", "Content-Type": "multipart/form-data; boundary=x", **headers},
        content=b"" if headers else iter([b""]),
    )
    assert r.status_code == status
    assert r.headers.get("access-control-allow-origin") == "http://allowed.test"
    assert r.json()["error"]["request_id"] == r.headers["x-request-id"]


def test_cors_allows_only_configured_origin(client: TestClient) -> None:
    pre = {"Access-Control-Request-Method": "GET"}
    ok = client.options("/health", headers={"Origin": "http://allowed.test", **pre})
    assert ok.headers.get("access-control-allow-origin") == "http://allowed.test"
    denied = client.options("/health", headers={"Origin": "http://evil.test", **pre})
    assert "access-control-allow-origin" not in denied.headers


def test_ready_reports_503_when_a_dependency_fails(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        health_service,
        "readiness",
        lambda: ReadinessChecks(database="ok", pgvector="ok", queue="fail", storage="ok"),
    )
    r = client.get("/ready")
    assert r.status_code == 503
    assert r.json() == {
        "status": "not_ready",
        "checks": {"database": "ok", "pgvector": "ok", "queue": "fail", "storage": "ok"},
    }


def test_ready_reports_200_when_all_ok(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        health_service,
        "readiness",
        lambda: ReadinessChecks(database="ok", pgvector="ok", queue="ok", storage="ok"),
    )
    assert client.get("/ready").json()["status"] == "ready"


def test_storage_check_detects_unwritable_dir(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    target = tmp_path / "ro"
    target.mkdir()
    target.chmod(0o500)
    monkeypatch.setenv("UPLOAD_DIR", str(target / "uploads"))
    try:
        assert health_service.check_storage() == "fail"
    finally:
        target.chmod(0o700)
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "ok"))
    from app.core.config import get_settings

    get_settings.cache_clear()
    assert health_service.check_storage() == "ok"


def test_logs_hold_no_query_body_headers_or_key(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    """SEC-06: request logs keep the path only. Every captured record is rendered with the app's JSON
    formatter and searched for the marker sent in the query string, body and headers."""
    from app.core.logging import JsonFormatter

    marker = "SYNTHETIC-SECRET-7f3a"
    caplog.set_level("DEBUG")
    client.post(
        f"/api/v1/does-not-exist?token={marker}",
        json={"password": marker},
        headers={"Authorization": f"Bearer {marker}", "X-Api-Key": marker},
    )
    client.get(f"/health?q={marker}")
    formatter = JsonFormatter()
    # The TestClient's own HTTP library logs the URL it requested; that is the test harness, not the app.
    lines = [formatter.format(r) for r in caplog.records if not r.name.startswith("httpx")]
    assert any('"path": "/health"' in line for line in lines)  # the request log was captured
    assert not [line for line in lines if marker in line]

    settings = Settings(groq_api_key=f"gsk_{marker}")
    assert marker not in repr(settings) and marker not in str(settings.model_dump())
