"""N-08 commit_turn (docs/small-nodes/N-08.md). The only node that mutates session state during turns."""

from __future__ import annotations

from datetime import datetime

from ..contracts import (CheckedSpeech, CommitReceipt, DebateSession, NodeResult, StepDiagnostic, TeamMemo,
                         TranscriptEntry)
from ..store import DebateStore, StoreError


def commit_turn(session: DebateSession, speech: CheckedSpeech, *, expected_index: int, now: datetime,
                store: DebateStore, proxy_by: str | None = None, timed_out: bool = False) -> NodeResult[CommitReceipt]:
    if session.cursor != expected_index:
        return NodeResult.fail("check_index", "STALE_TURN")

    if speech.source == "template":
        controller = "moderator"
    elif speech.source == "human":
        controller = "human"
    else:
        controller = "ai"
    entry = TranscriptEntry(
        index=session.cursor, seat=speech.seat, stage=speech.stage, speaker_seat=speech.speaker_seat,
        controller=controller, text=speech.text, proxy_by=proxy_by, timed_out=timed_out,
        raw_char_count=speech.raw_char_count, final_char_count=speech.final_char_count,
        violations=speech.violations, safety_flags=speech.safety_flags, source=speech.source,
        latency_ms=speech.latency_ms, committed_at=now)

    new = session.model_copy(deep=True)  # work on a copy so a failed save leaves the caller's session intact
    new.transcript.append(entry)
    if speech.team_memo and entry.seat[:3] in ("PRO", "CON"):
        memo = TeamMemo.from_agent(index=entry.index, seat=speech.speaker_seat, text=speech.team_memo)
        if memo is not None:
            new.team_memos.setdefault(entry.seat[:3], []).append(memo)
    new.cursor += 1
    new.version += 1
    nxt = new.order[new.cursor] if new.cursor < len(new.order) else None
    seat = new.roster.get(nxt.seat) if nxt else None
    new.turn_started_at = now if seat and seat.controller == "human" and nxt.stage != "opening" else None

    try:
        store.save(new, expected_version=session.version)
    except StoreError as e:
        return NodeResult.fail("persist", e.code, retryable=e.code == "STORE_WRITE_FAILED")
    store.append_event(new.debate_id, "turn_committed", index=entry.index, seat=entry.seat,
                       speaker_seat=entry.speaker_seat, proxy_by=proxy_by, timed_out=timed_out,
                       chars=entry.final_char_count, raw_chars=entry.raw_char_count, source=entry.source,
                       latency_ms=entry.latency_ms)
    return NodeResult(status="success", diagnostics={"persist": StepDiagnostic(status="success")},
                      data=CommitReceipt(debate_id=new.debate_id, index=entry.index, seat=entry.seat,
                                         new_cursor=new.cursor, new_version=new.version, entry=entry))
