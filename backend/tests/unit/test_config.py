from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.config import Settings

pytestmark = pytest.mark.unit


def test_defaults_are_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    s = Settings(_env_file=None)
    assert s.groq_model == "openai/gpt-oss-120b"
    assert s.ocr_engine == "rapidocr"
    assert s.validation_rounding_tolerance == Decimal("0.01")
    assert s.max_upload_bytes == 100 * 1024 * 1024
    assert s.groq_configured is False


def test_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_UPLOAD_MB", "5")
    monkeypatch.setenv("CORS_ORIGINS", '["http://example.test"]')
    monkeypatch.setenv("VALIDATION_ROUNDING_TOLERANCE", "0.05")
    s = Settings(_env_file=None)
    assert s.max_upload_bytes == 5 * 1024 * 1024
    assert s.cors_origins == ["http://example.test"]
    assert s.validation_rounding_tolerance == Decimal("0.05")


def test_empty_groq_key_means_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "")
    assert Settings(_env_file=None).groq_api_key is None


def test_groq_key_is_never_rendered(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = "gsk_" + "x" * 20  # synthetic, not a real key
    monkeypatch.setenv("GROQ_API_KEY", fake)
    s = Settings(_env_file=None)
    assert s.groq_configured
    assert fake not in repr(s)
    assert fake not in str(s.model_dump())


def test_wildcard_cors_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=["*"])


def test_verification_weights_must_sum_to_one() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, verify_weight_total=0.5)


def test_review_threshold_not_above_auto_match() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, verify_review_threshold=0.9, verify_auto_match_threshold=0.8)
