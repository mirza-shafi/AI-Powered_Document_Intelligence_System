"""Cache of validated LLM outputs, keyed by hash(prompt version + model + schema + normalised input).

Backed by Valkey with a TTL. A cache outage never fails extraction; it only costs an extra LLM call.
"""

from __future__ import annotations

import hashlib
import json
import logging
from abc import ABC, abstractmethod

log = logging.getLogger(__name__)


def cache_key(
    *, prompt_version: str, model: str, schema: dict, messages: list[dict[str, str]], variant: str = ""
) -> str:
    """`variant` carries provider settings that change the output (structured-output mode)."""
    normalized = [{"role": m["role"], "content": " ".join(m["content"].split())} for m in messages]
    payload = json.dumps(
        {"p": prompt_version, "m": model, "v": variant, "s": schema, "in": normalized},
        sort_keys=True,
        ensure_ascii=False,
    )
    return "llm:v2:" + hashlib.sha256(payload.encode()).hexdigest()


class LlmCache(ABC):
    @abstractmethod
    def get(self, key: str) -> str | None: ...

    @abstractmethod
    def set(self, key: str, value: str, ttl_seconds: int) -> None: ...


class NullCache(LlmCache):
    def get(self, key: str) -> str | None:
        return None

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        return None


class MemoryCache(LlmCache):
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.data.get(key)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self.data[key] = value


class ValkeyCache(LlmCache):
    def __init__(self, url: str) -> None:
        import redis

        self._client = redis.Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)

    def get(self, key: str) -> str | None:
        try:
            value = self._client.get(key)
        except Exception:  # cache is an optimisation; any backend error degrades to a miss
            log.warning("llm cache read failed")
            return None
        return value.decode() if isinstance(value, bytes) else value

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        try:
            self._client.set(key, value, ex=ttl_seconds)
        except Exception:
            log.warning("llm cache write failed")
