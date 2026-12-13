"""N-05 generate_speech (docs/small-nodes/N-05.md). One LLM call; falls back to a prepared speech."""

from __future__ import annotations

from typing import Callable

from ..contracts import NodeResult, SpeechDraft, StepDiagnostic, TurnContext
from ..llm import LLMError

MEMO_DELIM = "---MEMO---"


def parse_reply(text: str) -> tuple[str, str | None]:
    """Split on the last delimiter. Returns (speech, memo); memo is None when the delimiter is missing."""
    head, sep, tail = text.rpartition(MEMO_DELIM)
    if not sep:
        return text.strip(), None
    return head.strip(), tail.strip().splitlines()[0][:100] if tail.strip() else ""


def hide_memo(on_token: Callable[[str], None]) -> tuple[Callable[[str], None], Callable[[], None]]:
    """Wrap a token callback so nothing from the memo delimiter onward reaches the screen."""
    buf, sent, done = [], [0], [False]

    def feed(chunk: str) -> None:
        if done[0]:
            return
        buf.append(chunk)
        text = "".join(buf)
        cut = text.find(MEMO_DELIM)
        # Hold back a possible partial delimiter at the end of the buffer.
        safe = cut if cut >= 0 else max(sent[0], len(text) - len(MEMO_DELIM) + 1)
        if safe > sent[0]:
            on_token(text[sent[0]:safe])
            sent[0] = safe
        if cut >= 0:
            done[0] = True

    def flush() -> None:
        if not done[0]:
            text = "".join(buf)
            if len(text) > sent[0]:
                on_token(text[sent[0]:])
            done[0] = True

    return feed, flush


def load_fallback(topic: dict, team: str, stage: str) -> str | None:
    text = topic.get("fallback", {}).get(team, {}).get(stage)
    if not text and topic.get("brief"):
        cards = topic.get("evidence", {}).get(team, [])
        if cards:
            card_index = 1 if stage in ("rebuttal", "closing") and len(cards) > 1 else 0
            text = cards[card_index]["body"]
    return f"(예비 발언) {text}" if text else None


def generate_speech(ctx: TurnContext, llm, topic: dict, *,
                    on_token: Callable[[str], None] | None = None) -> NodeResult[SpeechDraft]:
    base = dict(seat=ctx.slot.seat, stage=ctx.slot.stage, speaker_seat=ctx.speaker_seat)
    feed, flush = hide_memo(on_token) if on_token else (None, None)
    diags = {}
    try:
        reply = llm.complete(ctx.system, ctx.user, on_token=feed)
        diags["call_llm"] = StepDiagnostic(status="success", latency_ms=reply.latency_ms, count=reply.attempts)
        if flush:
            flush()
        speech, memo = parse_reply(reply.text)
        if speech:
            if memo is None:
                diags["parse_reply"] = StepDiagnostic(status="failed", error_code="MEMO_DELIMITER_MISSING")
                return NodeResult(status="partial", diagnostics=diags, data=SpeechDraft(
                    **base, speech=speech, raw_char_count=len(speech), source="llm",
                    latency_ms=reply.latency_ms, attempts=reply.attempts))
            diags["parse_reply"] = StepDiagnostic(status="success")
            return NodeResult(status="success", diagnostics=diags, data=SpeechDraft(
                **base, speech=speech, team_memo=memo, raw_char_count=len(speech), source="llm",
                latency_ms=reply.latency_ms, attempts=reply.attempts))
        diags["parse_reply"] = StepDiagnostic(status="failed", error_code="LLM_EMPTY")
    except LLMError as e:
        diags["call_llm"] = StepDiagnostic(status="failed", error_code=e.code,
                                           retryable=e.code in {"LLM_RATE_LIMITED", "LLM_SERVER_ERROR", "LLM_TIMEOUT"})
        diags["parse_reply"] = StepDiagnostic(status="skipped", reason="NO_REPLY")

    fallback = load_fallback(topic, ctx.slot.seat[:3], ctx.slot.stage)
    if fallback is None:
        return NodeResult.fail("load_fallback", "FALLBACK_MISSING", diagnostics=diags)
    diags["load_fallback"] = StepDiagnostic(status="success")
    if on_token:
        on_token(fallback)
    return NodeResult(status="partial", outcome="fallback_used", diagnostics=diags, data=SpeechDraft(
        **base, speech=fallback, raw_char_count=0, source="fallback"))
