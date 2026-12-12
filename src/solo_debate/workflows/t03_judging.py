"""T-03 Judging (docs/big-nodes/T-03.md): N-09 -> N-10 -> N-11, with at most one fix retry."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ..config import SKILL_PATH
from ..contracts import Judgment, NodeResult, StepDiagnostic
from ..nodes.n03_resolve_next_turn import resolve_next_turn
from ..nodes.n09_load_judge_rubric import load_judge_rubric
from ..nodes.n10_request_judgment import request_judgment
from ..nodes.n11_validate_judgment import validate_judgment
from ..store import DebateStore, StoreError
from .t01_setup import _summary


def judge(debate_id: str, *, llm, store: DebateStore, now: datetime,
          skill_path: Path = SKILL_PATH) -> NodeResult[Judgment]:
    session = store.load(debate_id)
    if session is None:
        return NodeResult.fail("load", "DEBATE_NOT_FOUND")
    nt = resolve_next_turn(session, now)
    if nt.status == "error":
        return NodeResult(status="error", diagnostics={"n03_resolve_next_turn": _summary(nt)})
    if nt.data.kind == "finished":  # same debate, same verdict: never re-judge a stored result
        return NodeResult(status="success", outcome="already_judged", data=Judgment.model_validate(session.judgment))
    if nt.data.kind != "judge_ready":
        return NodeResult.fail("n03_resolve_next_turn", "NOT_JUDGE_READY", reason=nt.data.kind)

    rub = load_judge_rubric(skill_path)
    diags = {"n09_load_judge_rubric": _summary(rub)}
    if rub.status == "error":
        return NodeResult(status="error", diagnostics=diags)

    has_user = session.mode == "interactive"
    flags = [e.safety_flags for e in session.transcript if e.controller == "human"]
    fix_errors, calls = None, 0
    for attempt in ("first", "fix"):
        req = request_judgment(session.transcript, rub.data, motion=session.motion,
                               user_seat_id=session.user_seat_id, llm=llm, fix_errors=fix_errors)
        calls += 1
        diags[f"n10_request_judgment.{attempt}"] = _summary(req)
        if req.status == "error":
            if req.error_code != "JUDGMENT_NOT_JSON":
                return NodeResult(status="error", outcome=req.error_code, diagnostics=diags)
            fix_errors = ["JSON 형식이 아님"]
            continue
        val = validate_judgment(req.data, has_user=has_user, user_team=session.user_side if has_user else None,
                                user_safety_flags=flags)
        diags[f"n11_validate_judgment.{attempt}"] = _summary(val)
        if val.status != "error":
            break
        fix_errors = val.diagnostics["check_schema"].reason.split(";")
    else:
        return NodeResult(status="error", outcome="judgment_invalid", diagnostics=diags)

    judgment = val.data.model_copy(update={"debate_id": debate_id, "judged_at": now, "llm_calls": calls})
    saved = session.model_copy(update={"judgment": judgment.model_dump(mode="json"), "cursor": len(session.order),
                                       "version": session.version + 1, "turn_started_at": None})
    try:
        store.save(saved, expected_version=session.version)
    except StoreError as e:
        diags["persist"] = StepDiagnostic(status="failed", error_code=e.code, retryable=True)
        return NodeResult(status="error", outcome=e.code, diagnostics=diags)
    store.append_event(debate_id, "judged", winner=judgment.winner, totals=judgment.totals,
                       rubric_version=judgment.rubric_version, llm_calls=calls, fixed=judgment.fixed)
    diags["persist"] = StepDiagnostic(status="success")
    outcome = val.outcome or ("fixed" if judgment.fixed else None)
    return NodeResult(status=val.status, outcome=outcome, diagnostics=diags, data=judgment)
