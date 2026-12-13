"""T-01 Debate Setup (docs/big-nodes/T-01.md): N-01 -> N-02 -> create session -> N-03."""

from __future__ import annotations

import secrets
from datetime import datetime

from ..config import GENERATED_TOPIC_ID
from ..contracts import DebateSession, NodeResult, SetupRequest, SetupResult, StepDiagnostic
from ..nodes.n01_validate_setup import validate_setup
from ..nodes.n02_assign_roster import assign_roster
from ..nodes.n03_resolve_next_turn import resolve_next_turn
from ..order import order_for
from ..store import DebateStore, StoreError, load_personas, load_topics


def new_debate_id() -> str:
    return "dbt_" + secrets.token_hex(6)


def setup_debate(req: SetupRequest, *, store: DebateStore, now: datetime,
                 topics: list[dict] | None = None, personas: dict | None = None) -> NodeResult[SetupResult]:
    catalog = topics if topics is not None else load_topics()
    r1 = validate_setup(req, catalog)
    diags = {"n01_validate_setup": _summary(r1)}
    if r1.status == "error":
        return NodeResult(status="error", diagnostics=diags)
    setup = r1.data

    r2 = assign_roster(setup, personas if personas is not None else load_personas())
    diags["n02_assign_roster"] = _summary(r2)
    if r2.status == "error":
        return NodeResult(status="error", diagnostics=diags)

    session = DebateSession(
        debate_id=new_debate_id(),
        created_at=now,
        topic_id=setup.topic_id,
        motion=setup.motion,
        topic_snapshot=next(t for t in catalog if t["topic_id"] == setup.topic_id)
        if setup.topic_id == GENERATED_TOPIC_ID else None,
        team_size=setup.team_size,
        user_side=setup.user_side,
        user_seat_id=setup.user_seat_id,
        mode=setup.mode,
        roster=r2.data,
        order=order_for(setup.team_size),
        user_turn_seconds=setup.user_turn_seconds,
        interject_limit=setup.interject_limit,
        owner=setup.owner,
    )
    try:
        store.create(session)
        store.append_event(session.debate_id, "debate_created", topic_id=setup.topic_id,
                           team_size=setup.team_size, user_side=setup.user_side,
                           user_seat_id=setup.user_seat_id, mode=setup.mode, seed=r2.data.seed,
                           user_turn_seconds=setup.user_turn_seconds, interject_limit=setup.interject_limit)
    except StoreError as e:
        diags["create_session"] = StepDiagnostic(status="failed", error_code=e.code, retryable=True)
        return NodeResult(status="error", diagnostics=diags)
    diags["create_session"] = StepDiagnostic(status="success")

    r3 = resolve_next_turn(session, now)
    diags["n03_resolve_next_turn"] = _summary(r3)
    if r3.status == "error":
        return NodeResult(status="error", diagnostics=diags)

    return NodeResult(status="success", diagnostics=diags, data=SetupResult(
        debate_id=session.debate_id, roster=session.roster, order=session.order, next_turn=r3.data))


def _summary(r: NodeResult) -> StepDiagnostic:
    """Fold a child node result into one diagnostic entry, keeping its first error code."""
    if r.status == "error":
        return StepDiagnostic(status="failed", error_code=r.error_code, retryable=False)
    return StepDiagnostic(status="success")
