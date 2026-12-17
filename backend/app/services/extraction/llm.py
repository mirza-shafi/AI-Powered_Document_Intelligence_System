"""LLM provider interface and the Groq implementation.

Retry policy (ADR-014): bounded attempts (LLM_MAX_RETRIES), exponential backoff with full jitter,
429 honours retry-after (or the x-ratelimit reset headers), timeouts and 5xx retried, other 4xx not.
Before each request the provider waits if the last x-ratelimit-remaining-tokens shows the request
would not fit the current minute (free tier: 8,000 tokens/min observed). The API key is never logged.
"""

from __future__ import annotations

import logging
import random
import re
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings

log = logging.getLogger(__name__)


@dataclass(slots=True)
class LlmUsage:
    """Per-job counters, copied into processing_jobs.llm_* columns."""

    requests: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    retries: int = 0
    rate_limited: int = 0  # HTTP 429 responses
    cache_hits: int = 0
    repairs: int = 0


class LlmError(Exception):
    """LLM call failed after the retry policy. `code` is stable and safe to store."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class LlmOutputError(LlmError):
    """The provider rejected or could not produce schema-valid JSON (candidate for one repair retry)."""

    def __init__(self, message: str) -> None:
        super().__init__("LLM_BAD_OUTPUT", message)


class LlmProvider(ABC):
    model: str
    # Anything besides the model that changes the output (e.g. structured-output mode); part of the cache key.
    cache_variant: str = ""

    @abstractmethod
    def complete_json(self, *, messages: list[dict[str, str]], schema: dict, schema_name: str, usage: LlmUsage) -> str:
        """Return the raw JSON text of one completion constrained to `schema`."""


_DURATION_PART = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)")


def parse_reset(value: str | None) -> float | None:
    """Parse Groq reset durations such as '1m26.4s', '5.017s', '120ms' into seconds."""
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        pass
    parts = _DURATION_PART.findall(value)
    if not parts:
        return None
    scale = {"h": 3600.0, "m": 60.0, "s": 1.0, "ms": 0.001}
    return sum(float(n) * scale[u] for n, u in parts)


def estimate_tokens(messages: list[dict[str, str]]) -> int:
    return sum(len(m.get("content", "")) for m in messages) // 4 + 600  # + room for the reply


class GroqProvider(LlmProvider):
    def __init__(
        self,
        settings: Settings,
        client: Any | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        rng: random.Random | None = None,
    ) -> None:
        if client is None:
            if not settings.groq_configured:
                raise LlmError("LLM_NOT_CONFIGURED", "GROQ_API_KEY is not configured")
            from groq import Groq

            # SDK retries disabled: one retry policy, ours, so counters are accurate.
            client = Groq(
                api_key=settings.groq_api_key.get_secret_value(),
                timeout=settings.llm_timeout_seconds,
                max_retries=0,
            )
        self._client = client
        self.model = settings.groq_model
        self._mode = settings.llm_structured_mode
        self.cache_variant = f"mode={self._mode}"
        self._max_retries = settings.llm_max_retries
        self._max_backoff = settings.llm_max_backoff_seconds
        self._sleep, self._clock = sleep, clock
        self._rng = rng or random.Random()
        self._lock = threading.Lock()
        self._remaining_tokens: int | None = None
        self._tokens_reset_at: float = 0.0

    # --- rate-limit bookkeeping -------------------------------------------------------------
    def _record_headers(self, headers: Any) -> None:
        try:
            remaining = headers.get("x-ratelimit-remaining-tokens")
            reset = parse_reset(headers.get("x-ratelimit-reset-tokens"))
        except AttributeError:
            return
        with self._lock:
            if remaining is not None:
                try:
                    self._remaining_tokens = int(float(remaining))
                except ValueError:
                    self._remaining_tokens = None
            if reset is not None:
                self._tokens_reset_at = self._clock() + reset

    def _throttle(self, needed: int) -> None:
        with self._lock:
            remaining, reset_at = self._remaining_tokens, self._tokens_reset_at
        wait = reset_at - self._clock()
        if remaining is not None and remaining < needed and wait > 0:
            wait = min(wait, self._max_backoff)
            log.info("llm throttle: waiting for token window", extra={"wait_s": round(wait, 2)})
            self._sleep(wait)
            with self._lock:
                self._remaining_tokens = None

    def _backoff(self, attempt: int) -> float:
        return self._rng.uniform(0, min(self._max_backoff, 1.0 * 2**attempt))  # full jitter

    @staticmethod
    def _retry_after(headers: Any) -> float | None:
        if headers is None:
            return None
        for key in ("retry-after", "x-ratelimit-reset-tokens", "x-ratelimit-reset-requests"):
            value = parse_reset(headers.get(key))
            if value is not None:
                return value
        return None

    # --- request ---------------------------------------------------------------------------
    def _response_format(self, schema: dict, schema_name: str) -> dict:
        if self._mode == "json_schema":
            return {"type": "json_schema", "json_schema": {"name": schema_name, "strict": True, "schema": schema}}
        return {"type": "json_object"}

    def complete_json(self, *, messages: list[dict[str, str]], schema: dict, schema_name: str, usage: LlmUsage) -> str:
        import groq

        attempt = 0
        while True:
            self._throttle(estimate_tokens(messages))
            delay: float | None
            try:
                usage.requests += 1
                raw = self._client.chat.completions.with_raw_response.create(
                    model=self.model,
                    messages=messages,
                    temperature=0,
                    response_format=self._response_format(schema, schema_name),
                )
                self._record_headers(raw.headers)
                completion = raw.parse()
                if completion.usage is not None:
                    usage.tokens_in += completion.usage.prompt_tokens or 0
                    usage.tokens_out += completion.usage.completion_tokens or 0
                choice = completion.choices[0]
                if choice.finish_reason == "length":
                    raise LlmOutputError("Model output was cut off (length limit)")
                return choice.message.content or ""
            except groq.RateLimitError as exc:
                usage.rate_limited += 1
                self._record_headers(exc.response.headers)
                delay = self._retry_after(exc.response.headers)
                if delay is not None and delay > self._max_backoff:
                    # e.g. the daily request quota is spent: waiting inside a worker is pointless.
                    raise LlmError("LLM_RATE_LIMITED", "LLM rate limit reached; retry later") from exc
                delay = (delay if delay is not None else self._backoff(attempt)) + self._rng.uniform(0, 0.5)
                code = "LLM_RATE_LIMITED"
            except (groq.APITimeoutError, groq.APIConnectionError) as exc:
                delay, code = (
                    self._backoff(attempt),
                    "LLM_TIMEOUT" if isinstance(exc, groq.APITimeoutError) else "LLM_UNAVAILABLE",
                )
            except groq.InternalServerError:
                delay, code = self._backoff(attempt), "LLM_UNAVAILABLE"
            except groq.BadRequestError as exc:
                body = exc.body if isinstance(exc.body, dict) else {}
                err = body.get("error", body) if isinstance(body, dict) else {}
                if isinstance(err, dict) and err.get("code") in ("json_validate_failed", "output_parse_failed"):
                    raise LlmOutputError("Model output did not match the schema") from exc
                raise LlmError("LLM_REQUEST_REJECTED", "LLM request was rejected") from exc
            except (groq.AuthenticationError, groq.PermissionDeniedError) as exc:
                raise LlmError("LLM_NOT_CONFIGURED", "LLM credentials were rejected") from exc
            except groq.APIStatusError as exc:
                raise LlmError("LLM_REQUEST_REJECTED", f"LLM request failed (HTTP {exc.status_code})") from exc

            attempt += 1
            if attempt > self._max_retries:
                raise LlmError(code, "LLM request failed after retries")
            usage.retries += 1
            log.warning("llm retry", extra={"attempt": attempt, "code": code, "delay_s": round(delay, 2)})
            self._sleep(min(delay, self._max_backoff))
