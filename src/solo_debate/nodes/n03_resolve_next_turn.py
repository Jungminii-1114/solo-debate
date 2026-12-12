"""N-03 resolve_next_turn (docs/small-nodes/N-03.md). Pure, read-only, no LLM."""

from __future__ import annotations

from datetime import datetime, timedelta

from ..config import USER_TURN_SECONDS
from ..contracts import DebateSession, NextTurn, NodeResult, StepDiagnostic


def resolve_next_turn(session: DebateSession, now: datetime) -> NodeResult[NextTurn]:
    order = session.order
    if session.judgment is not None:
        return NodeResult(status="success", diagnostics={"resolve_next_turn": StepDiagnostic(status="success")},
                          data=NextTurn(kind="finished", slot=None, remaining_slots=0))
    if not 0 <= session.cursor < len(order):
        return NodeResult.fail("resolve_next_turn", "STATE_CORRUPT", reason="cursor out of range")

    slot = order[session.cursor]
    remaining = len(order) - session.cursor
    ok = {"resolve_next_turn": StepDiagnostic(status="success")}

    if slot.stage == "judgment":
        return NodeResult(status="success", diagnostics=ok,
                          data=NextTurn(kind="judge_ready", slot=slot, remaining_slots=remaining))
    if slot.stage == "opening":
        return NodeResult(status="success", diagnostics=ok,
                          data=NextTurn(kind="agent_turn", slot=slot, is_opening=True, remaining_slots=remaining))

    seat = session.roster.get(slot.seat)
    if seat is None:
        return NodeResult.fail("classify_slot", "STATE_CORRUPT", reason="seat not in roster")
    if seat.controller == "ai":
        return NodeResult(status="success", diagnostics=ok,
                          data=NextTurn(kind="agent_turn", slot=slot, remaining_slots=remaining))

    if session.turn_started_at is None:
        return NodeResult.fail("classify_slot", "STATE_CORRUPT", reason="user turn without start time")
    deadline = session.turn_started_at + timedelta(seconds=USER_TURN_SECONDS)
    left = max(0, int((deadline - now).total_seconds()))
    return NodeResult(status="success", diagnostics=ok, data=NextTurn(
        kind="user_turn", slot=slot, deadline_at=deadline, seconds_left=left, remaining_slots=remaining))
