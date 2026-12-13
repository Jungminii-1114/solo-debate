"""N-07 accept_user_speech (docs/small-nodes/N-07.md). Pure. Server clock decides timeouts."""

from __future__ import annotations

from datetime import datetime, timedelta

from ..config import INTERJECT_LIMIT, INTERJECT_MAX_CHARS, SPEECH_MAX_CHARS, USER_TURN_GRACE_SECONDS
from ..contracts import CheckedSpeech, DebateSession, NextTurn, NodeResult, StepDiagnostic, TranscriptEntry


def accept_user_speech(next_turn: NextTurn, seat: str, text: str, now: datetime,
                       terms: list[str]) -> NodeResult[CheckedSpeech]:
    if next_turn.kind == "finished":
        return NodeResult.fail("check_turn", "DEBATE_FINISHED")
    if next_turn.kind != "user_turn" or next_turn.slot.seat != seat:
        return NodeResult.fail("check_turn", "NOT_YOUR_TURN")
    diags = {"check_turn": StepDiagnostic(status="success")}

    # Timeout is checked before content: a late submission is dropped whatever it says.
    if now > next_turn.deadline_at + timedelta(seconds=USER_TURN_GRACE_SECONDS):
        diags["check_deadline"] = StepDiagnostic(status="success", reason="TIMED_OUT")
        return NodeResult(status="success", outcome="timed_out", diagnostics=diags)
    diags["check_deadline"] = StepDiagnostic(status="success")

    text = text.strip()
    if not text:
        return NodeResult.fail("check_text", "EMPTY_SPEECH", diagnostics=diags)
    if len(text) > SPEECH_MAX_CHARS:
        return NodeResult.fail("check_text", "TOO_LONG", count=len(text), diagnostics=diags)
    diags["check_text"] = StepDiagnostic(status="success")

    flags = sum(text.count(t) for t in terms)  # flag only; user text is kept verbatim (N-11 applies the penalty)
    diags["detect_terms"] = StepDiagnostic(status="success", count=flags)
    return NodeResult(status="success", outcome="accepted", diagnostics=diags, data=CheckedSpeech(
        seat=seat, stage=next_turn.slot.stage, speaker_seat=seat, text=text, raw_char_count=len(text),
        final_char_count=len(text), violations=["SAFETY_FLAGGED"] if flags else [], safety_flags=flags,
        source="human"))


def interjections_left(session: DebateSession) -> int:
    return INTERJECT_LIMIT - sum(e.stage == "interjection" for e in session.transcript)


def interjection_open(session: DebateSession, next_turn: NextTurn) -> str | None:
    """None if the user may interject now, else the reason code.

    Window: right after an opposing AI speech, while the next slot is still an AI turn. Max INTERJECT_LIMIT per debate.
    """
    if not session.user_seat_id:
        return "NO_USER_SEAT"
    if next_turn.kind != "agent_turn":
        return "NOT_INTERJECT_TIME"
    last = session.transcript[-1] if session.transcript else None
    if last is None or last.controller != "ai" or last.seat[:3] == session.user_side:
        return "NOT_AFTER_OPPONENT"
    if interjections_left(session) <= 0:
        return "INTERJECT_LIMIT"
    return None


def accept_interjection(session: DebateSession, next_turn: NextTurn, text: str, now: datetime,
                        terms: list[str]) -> NodeResult[TranscriptEntry]:
    code = interjection_open(session, next_turn)
    if code:
        return NodeResult.fail("check_window", code)
    text = text.strip()
    if not text:
        return NodeResult.fail("check_text", "EMPTY_SPEECH")
    if len(text) > INTERJECT_MAX_CHARS:
        return NodeResult.fail("check_text", "TOO_LONG", count=len(text))
    flags = sum(text.count(t) for t in terms)
    seat = session.user_seat_id
    return NodeResult(status="success", diagnostics={"check_text": StepDiagnostic(status="success", count=flags)},
                      data=TranscriptEntry(
                          index=session.transcript[-1].index, seat=seat, stage="interjection", speaker_seat=seat,
                          controller="human", text=text, raw_char_count=len(text), final_char_count=len(text),
                          violations=["SAFETY_FLAGGED"] if flags else [], safety_flags=flags, source="human",
                          committed_at=now))
