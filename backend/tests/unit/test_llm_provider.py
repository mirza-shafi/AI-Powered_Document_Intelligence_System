"""GroqProvider retry, rate-limit and error mapping, using a fake SDK client (no network)."""

from types import SimpleNamespace

import groq
import httpx
import pytest

from app.core.config import Settings
from app.services.extraction.llm import GroqProvider, LlmError, LlmOutputError, LlmUsage, parse_reset

pytestmark = pytest.mark.unit
REQ = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


def _settings(**kw) -> Settings:
    base = dict(groq_api_key="test-not-a-real-key", llm_max_retries=2, llm_max_backoff_seconds=30)
    return Settings(**(base | kw))


class Raw:
    def __init__(self, content='{"ok": true}', headers=None, finish="stop", tokens=(120, 30)):
        self.headers = httpx.Headers(headers or {})
        self._completion = SimpleNamespace(
            model="openai/gpt-oss-120b",
            choices=[SimpleNamespace(finish_reason=finish, message=SimpleNamespace(content=content))],
            usage=SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1]),
        )

    def parse(self):
        return self._completion


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(with_raw_response=SimpleNamespace(create=self._create)))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _status(cls, code: int, headers=None, body=None):
    return cls("synthetic", response=httpx.Response(code, headers=headers or {}, request=REQ), body=body)


def _provider(script, **kw):
    sleeps: list[float] = []
    client = FakeClient(script)
    p = GroqProvider(_settings(**kw), client=client, sleep=sleeps.append, clock=lambda: 1000.0)
    return p, client, sleeps


def _call(p) -> tuple[str, LlmUsage]:
    usage = LlmUsage()
    out = p.complete_json(
        messages=[{"role": "user", "content": "x"}], schema={"type": "object"}, schema_name="t", usage=usage
    )
    return out, usage


def test_success_records_usage_and_strict_schema_request() -> None:
    p, client, sleeps = _provider([Raw()])
    out, usage = _call(p)
    assert out == '{"ok": true}'
    assert (usage.requests, usage.tokens_in, usage.tokens_out, usage.retries) == (1, 120, 30, 0)
    fmt = client.calls[0]["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    assert client.calls[0]["temperature"] == 0 and not sleeps


def test_json_object_mode() -> None:
    p, client, _ = _provider([Raw()], llm_structured_mode="json_object")
    _call(p)
    assert client.calls[0]["response_format"] == {"type": "json_object"}


def test_429_honours_retry_after() -> None:
    p, _, sleeps = _provider([_status(groq.RateLimitError, 429, {"retry-after": "7"}), Raw()])
    _, usage = _call(p)
    assert usage.rate_limited == 1 and usage.retries == 1 and usage.requests == 2
    assert 7 <= sleeps[0] <= 7.5


def test_429_with_long_reset_fails_fast() -> None:
    p, client, sleeps = _provider([_status(groq.RateLimitError, 429, {"retry-after": "3600"})])
    with pytest.raises(LlmError) as exc:
        _call(p)
    assert exc.value.code == "LLM_RATE_LIMITED" and not sleeps and len(client.calls) == 1


def test_timeouts_are_retried_with_bounded_attempts() -> None:
    p, client, sleeps = _provider([groq.APITimeoutError(request=REQ)] * 3)
    with pytest.raises(LlmError) as exc:
        _call(p)
    assert exc.value.code == "LLM_TIMEOUT"
    assert len(client.calls) == 3 and len(sleeps) == 2  # 1 try + LLM_MAX_RETRIES=2
    assert all(0 <= s <= 30 for s in sleeps)


def test_server_error_then_success() -> None:
    p, _, _ = _provider([_status(groq.InternalServerError, 503), Raw()])
    _, usage = _call(p)
    assert usage.retries == 1


def test_schema_validation_failure_is_output_error() -> None:
    body = {"error": {"code": "json_validate_failed", "message": "x"}}
    p, client, _ = _provider([_status(groq.BadRequestError, 400, body=body)])
    with pytest.raises(LlmOutputError):
        _call(p)
    assert len(client.calls) == 1  # not retried here; the extractor does one repair retry


def test_other_400_is_not_retried() -> None:
    p, client, _ = _provider([_status(groq.BadRequestError, 400, body={"error": {"code": "model_not_found"}})])
    with pytest.raises(LlmError) as exc:
        _call(p)
    assert exc.value.code == "LLM_REQUEST_REJECTED" and len(client.calls) == 1


def test_auth_error() -> None:
    p, _, _ = _provider([_status(groq.AuthenticationError, 401)])
    with pytest.raises(LlmError) as exc:
        _call(p)
    assert exc.value.code == "LLM_NOT_CONFIGURED"


def test_truncated_output_is_output_error() -> None:
    p, _, _ = _provider([Raw(finish="length")])
    with pytest.raises(LlmOutputError):
        _call(p)


def test_throttles_when_token_window_is_spent() -> None:
    headers = {"x-ratelimit-remaining-tokens": "10", "x-ratelimit-reset-tokens": "4.5s"}
    p, _, sleeps = _provider([Raw(headers=headers), Raw()])
    _call(p)
    _call(p)
    assert sleeps == [4.5]


def test_missing_key_refused() -> None:
    with pytest.raises(LlmError) as exc:
        GroqProvider(Settings(groq_api_key=""))
    assert exc.value.code == "LLM_NOT_CONFIGURED"


def test_key_not_in_repr_or_errors() -> None:
    s = _settings()
    assert "test-not-a-real-key" not in repr(s) and "test-not-a-real-key" not in str(s.model_dump())


@pytest.mark.parametrize(
    "value,seconds",
    [("1m26.4s", 86.4), ("5.017s", 5.017), ("120ms", 0.12), ("2", 2.0), ("1h2m", 3720.0), (None, None), ("x", None)],
)
def test_parse_reset(value, seconds) -> None:
    assert parse_reset(value) == (pytest.approx(seconds) if seconds is not None else None)
