"""T-02 Turn Cycle (docs/big-nodes/T-02.md). One call = one slot."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from ..config import DATA_DIR
from ..contracts import (TEAM_MEMO_LABELS, CheckedSpeech, DebateSession, NodeResult, StepDiagnostic,
                         TeamMemo, TeamMemoKind, TranscriptEntry, TurnResult)
from ..nodes.n03_resolve_next_turn import resolve_next_turn
from ..nodes.n04_build_turn_context import build_turn_context
from ..nodes.n05_generate_speech import generate_speech, load_fallback
from ..nodes.n06_enforce_speech_rules import enforce_speech_rules
from ..nodes.n07_accept_user_speech import accept_interjection, accept_user_speech
from ..nodes.n08_commit_turn import commit_turn
from ..store import DebateStore, StoreError, load_personas, load_topics
from .t01_setup import _summary


def load_terms() -> list[str]:
    return [t.strip() for t in (DATA_DIR / "safety_terms.txt").read_text(encoding="utf-8").splitlines() if t.strip()]


def _topic(session: DebateSession) -> dict:
    if session.topic_snapshot is not None:
        return session.topic_snapshot
    return next(t for t in load_topics() if t["topic_id"] == session.topic_id)


def _load(store: DebateStore, debate_id: str, now: datetime):
    session = store.load(debate_id)
    if session is None:
        return None, None, NodeResult.fail("load", "DEBATE_NOT_FOUND")
    r = resolve_next_turn(session, now)
    if r.status == "error":
        return None, None, NodeResult(status="error", diagnostics={"n03_resolve_next_turn": _summary(r)})
    return session, r.data, None


def _finish(store, debate_id, receipt_r, diags, now, *, outcome=None, status="success", **flags) -> NodeResult[TurnResult]:
    diags["n08_commit_turn"] = _summary(receipt_r)
    if receipt_r.status == "error":
        return NodeResult(status="error", diagnostics=diags)
    nxt = resolve_next_turn(store.load(debate_id), now).data
    return NodeResult(status=status, outcome=outcome, diagnostics=diags,
                      data=TurnResult(entry=receipt_r.data.entry, next_turn=nxt, **flags))


def _ai_speech(session, slot, llm, terms, diags, *, proxy_for=None, on_token=None):
    """N-04 -> N-05 -> N-06. Returns (CheckedSpeech | None, fallback_used, truncated, speaker)."""
    topic = _topic(session)
    ctx_r = build_turn_context(session, slot, topic, load_personas(), proxy_for=proxy_for)
    diags["n04_build_turn_context"] = _summary(ctx_r)
    if ctx_r.status == "error":
        return None, False, False, None
    ctx = ctx_r.data

    gen = generate_speech(ctx, llm, topic, on_token=on_token)
    diags["n05_generate_speech"] = _summary(gen)
    if gen.status == "error":
        return None, False, False, ctx.speaker_seat
    fallback_used = gen.outcome == "fallback_used"

    chk = enforce_speech_rules(gen.data, terms)
    if chk.status == "error":  # empty after cleanup: swap in the prepared speech once
        fb = load_fallback(topic, slot.seat[:3], slot.stage)
        if fb is None:
            diags["n06_enforce_speech_rules"] = _summary(chk)
            return None, False, False, ctx.speaker_seat
        chk = enforce_speech_rules(gen.data.model_copy(update={"speech": fb, "source": "fallback"}), terms)
        fallback_used = True
    diags["n06_enforce_speech_rules"] = _summary(chk)
    return chk.data, fallback_used, chk.outcome == "truncated", ctx.speaker_seat


def run_agent_turn(debate_id: str, *, llm, store: DebateStore, now: datetime,
                   on_token: Callable[[str], None] | None = None) -> NodeResult[TurnResult]:
    session, nt, err = _load(store, debate_id, now)
    if err:
        return err
    if nt.kind != "agent_turn":
        return NodeResult.fail("n03_resolve_next_turn", "NOT_AGENT_TURN", reason=nt.kind)
    diags = {"n03_resolve_next_turn": StepDiagnostic(status="success")}

    if nt.is_opening:
        ctx = build_turn_context(session, nt.slot, {}, {})
        diags["n04_build_turn_context"] = _summary(ctx)
        if ctx.status == "error":
            return NodeResult(status="error", diagnostics=diags)
        text = ctx.data.opening_text
        if on_token:
            on_token(text)
        speech = CheckedSpeech(seat="MOD", stage="opening", speaker_seat="MOD", text=text,
                               raw_char_count=len(text), final_char_count=len(text), source="template")
        r = commit_turn(session, speech, expected_index=nt.slot.index, now=now, store=store)
        return _finish(store, debate_id, r, diags, now)

    speech, fb, truncated, _ = _ai_speech(session, nt.slot, llm, load_terms(), diags, on_token=on_token)
    if speech is None:
        return NodeResult(status="error", diagnostics=diags)
    r = commit_turn(session, speech, expected_index=nt.slot.index, now=now, store=store)
    return _finish(store, debate_id, r, diags, now, status="partial" if fb else "success",
                   outcome="fallback_used" if fb else None, truncated=truncated, fallback_used=fb)


def submit_user_turn(debate_id: str, seat: str, text: str, *, llm, store: DebateStore,
                     now: datetime) -> NodeResult[TurnResult]:
    session, nt, err = _load(store, debate_id, now)
    if err:
        return err
    terms = load_terms()
    acc = accept_user_speech(nt, seat, text, now, terms)
    diags = {"n03_resolve_next_turn": StepDiagnostic(status="success"), "n07_accept_user_speech": _summary(acc)}
    if acc.status == "error":
        return NodeResult(status="error", diagnostics=diags)

    if acc.outcome == "accepted":
        r = commit_turn(session, acc.data, expected_index=nt.slot.index, now=now, store=store)
        return _finish(store, debate_id, r, diags, now)

    # timed_out: a teammate AI speaks in the user's slot.
    store.append_event(debate_id, "user_timeout", seat=seat, index=nt.slot.index)
    speech, fb, truncated, speaker = _ai_speech(session, nt.slot, llm, terms, diags, proxy_for=nt.slot.seat)
    if speech is None:
        return NodeResult(status="error", diagnostics=diags)
    r = commit_turn(session, speech, expected_index=nt.slot.index, now=now, store=store,
                    proxy_by=speaker, timed_out=True)
    return _finish(store, debate_id, r, diags, now, outcome="timed_out",
                   timed_out=True, truncated=truncated, fallback_used=fb)


def submit_interjection(debate_id: str, text: str, *, store: DebateStore, now: datetime) -> NodeResult[TranscriptEntry]:
    """User cuts in after an opposing speech. Adds a transcript entry; order and cursor stay as they are."""
    session, nt, err = _load(store, debate_id, now)
    if err:
        return err
    acc = accept_interjection(session, nt, text, now, load_terms())
    if acc.status == "error":
        return acc
    new = session.model_copy(deep=True)
    new.transcript.append(acc.data)
    new.version += 1
    try:
        store.save(new, expected_version=session.version)
    except StoreError as e:
        return NodeResult.fail("persist", e.code, retryable=e.code == "STORE_WRITE_FAILED")
    store.append_event(debate_id, "interjection", index=acc.data.index, seat=acc.data.seat)
    return NodeResult(status="success", diagnostics=acc.diagnostics, data=acc.data)


def submit_team_memo(debate_id: str, text: str, kind: TeamMemoKind, *, store: DebateStore) -> NodeResult[TeamMemo]:
    """Append a memo to the participant's team without consuming a turn."""
    text = text.strip()
    if not text:
        return NodeResult.fail("check_memo", "EMPTY_MEMO")
    if kind not in TEAM_MEMO_LABELS:
        return NodeResult.fail("check_memo", "INVALID_MEMO_KIND")

    for _ in range(2):
        session = store.load(debate_id)
        if session is None:
            return NodeResult.fail("load", "DEBATE_NOT_FOUND")
        author = session.roster.get(session.user_seat_id) if session.user_seat_id else None
        if author is None or author.controller != "human" or author.team is None:
            return NodeResult.fail("check_author", "NO_USER_SEAT")
        memo = TeamMemo(index=session.cursor, seat=author.seat, memo=text, kind=kind)
        session.team_memos.setdefault(author.team, []).append(memo)
        version = session.version
        session.version += 1
        try:
            store.save(session, expected_version=version)
        except StoreError as e:
            if e.code == "STALE_STATE":
                continue
            return NodeResult.fail("persist", e.code, retryable=e.code == "STORE_WRITE_FAILED")
        return NodeResult(status="success", data=memo)
    return NodeResult.fail("persist", "STALE_STATE", retryable=True)
