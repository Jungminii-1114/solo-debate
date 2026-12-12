"""N-07 accept_user_speech (docs/small-nodes/N-07.md). Pure. Server clock decides timeouts."""

from __future__ import annotations

from datetime import datetime, timedelta

from ..config import SPEECH_MAX_CHARS, USER_TURN_GRACE_SECONDS
from ..contracts import CheckedSpeech, NextTurn, NodeResult, StepDiagnostic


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
