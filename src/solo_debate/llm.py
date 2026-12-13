"""H-01: LLM adapter. GeminiAdapter for real calls, FakeAdapter for tests (docs/architecture.md §4)."""

from __future__ import annotations

import os
import time
from typing import Callable

from pydantic import BaseModel

RETRYABLE = {"LLM_RATE_LIMITED", "LLM_SERVER_ERROR", "LLM_TIMEOUT"}
BACKOFF_S = (2, 4)


class LLMError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class LLMReply(BaseModel):
    text: str
    latency_ms: int
    attempts: int = 1


OnToken = Callable[[str], None] | None


def with_retry(call: Callable[[], str], *, sleep=time.sleep, can_retry: Callable[[], bool] = lambda: True) -> LLMReply:
    """Run call(); retry retryable LLMErrors with 2s/4s backoff. Raises the last LLMError."""
    start = time.monotonic()
    for attempt in range(1, len(BACKOFF_S) + 2):
        try:
            text = call()
            if not text.strip():
                raise LLMError("LLM_EMPTY")
            return LLMReply(text=text, latency_ms=int((time.monotonic() - start) * 1000), attempts=attempt)
        except LLMError as e:
            if e.code not in RETRYABLE or attempt > len(BACKOFF_S) or not can_retry():
                raise
            sleep(BACKOFF_S[attempt - 1])
    raise AssertionError("unreachable")


class GeminiAdapter:
    def __init__(self, api_key: str, model: str, *, min_interval_s: float = 0.0):
        from google import genai
        from google.genai import types

        self._types = types
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=30_000))
        self.model = model
        self._min_interval_s = min_interval_s
        self._last_call = 0.0

    @classmethod
    def from_env(cls) -> "GeminiAdapter":
        key, model = os.environ.get("GEMINI_API_KEY"), os.environ.get("GEMINI_MODEL")
        if not key or not model:
            raise LLMError("CONFIG_MISSING")
        return cls(key, model, min_interval_s=float(os.environ.get("MIN_CALL_INTERVAL_S", "0")))

    def complete(self, system: str, user: str, *, json_mode: bool = False, on_token: OnToken = None,
                 temperature: float | None = None, response_json_schema: dict | None = None) -> LLMReply:
        config = self._types.GenerateContentConfig(
            system_instruction=system or None,
            response_mime_type="application/json" if json_mode or response_json_schema is not None else None,
            response_json_schema=response_json_schema,
            temperature=temperature,
        )
        streamed = False

        def call() -> str:
            nonlocal streamed
            self._wait_interval()
            try:
                if on_token is None:
                    return self._client.models.generate_content(model=self.model, contents=user, config=config).text or ""
                parts = []
                for chunk in self._client.models.generate_content_stream(model=self.model, contents=user, config=config):
                    if chunk.text:
                        streamed = True
                        parts.append(chunk.text)
                        on_token(chunk.text)
                return "".join(parts)
            except LLMError:
                raise
            except Exception as e:  # SDK/network errors -> stable codes; never leak the message (may echo the request)
                raise LLMError(_classify(e)) from None

        # A stream that already showed text to the user must not restart from scratch.
        return with_retry(call, can_retry=lambda: not streamed)

    def _wait_interval(self) -> None:
        wait = self._last_call + self._min_interval_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()


def _classify(e: Exception) -> str:
    from google.genai import errors

    if isinstance(e, errors.APIError):
        if e.code == 429:
            return "LLM_RATE_LIMITED"
        if e.code and e.code >= 500:
            return "LLM_SERVER_ERROR"
        return "LLM_BAD_REQUEST"
    if "timeout" in type(e).__name__.lower():
        return "LLM_TIMEOUT"
    return "LLM_SERVER_ERROR"


class FakeAdapter:
    """Returns queued replies in order. An LLMError item is raised as an already-retried failure."""

    def __init__(self, replies: list[str | LLMError]):
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete(self, system: str, user: str, *, json_mode: bool = False, on_token: OnToken = None,
                 temperature: float | None = None, response_json_schema: dict | None = None) -> LLMReply:
        self.calls.append({"system": system, "user": user, "json_mode": json_mode, "temperature": temperature})
        item = self.replies.pop(0)
        if isinstance(item, LLMError):
            raise item
        if on_token:
            for i in range(0, len(item), 7):  # small chunks so delimiter splitting is exercised
                on_token(item[i:i + 7])
        return LLMReply(text=item, latency_ms=1)
