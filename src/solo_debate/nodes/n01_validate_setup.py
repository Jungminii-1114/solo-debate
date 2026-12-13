"""N-01 validate_setup (docs/small-nodes/N-01.md). Pure, no LLM."""

from __future__ import annotations

from ..config import INTERJECT_LIMIT_RANGE, USER_TURN_SECONDS_RANGE
from ..contracts import NodeResult, SetupRequest, StepDiagnostic, ValidatedSetup


def check_topic(topic_id: int, topics: list[dict]) -> tuple[dict | None, str | None]:
    topic = next((t for t in topics if t["topic_id"] == topic_id), None)
    if topic is None:
        return None, "TOPIC_NOT_FOUND"
    if not topic.get("playable", False):
        return None, "TOPIC_NOT_PLAYABLE"
    return topic, None


def check_team(team_size: int, user_side: str, user_seat: int | None) -> list[str]:
    errors = []
    if team_size not in (3, 4):
        errors.append("INVALID_TEAM_SIZE")
    if user_side not in ("PRO", "CON"):
        errors.append("INVALID_SIDE")
    if user_seat is not None and team_size in (3, 4) and not 1 <= user_seat <= team_size:
        errors.append("INVALID_SEAT")
    return errors


def check_rules(user_turn_seconds: int, interject_limit: int) -> list[str]:
    errors = []
    lo, hi = USER_TURN_SECONDS_RANGE
    if not lo <= user_turn_seconds <= hi:
        errors.append("INVALID_TURN_SECONDS")
    lo, hi = INTERJECT_LIMIT_RANGE
    if not lo <= interject_limit <= hi:
        errors.append("INVALID_INTERJECT_LIMIT")
    return errors


def resolve_mode(user_seat: int | None) -> str:
    return "auto" if user_seat is None else "interactive"


def validate_setup(req: SetupRequest, topics: list[dict]) -> NodeResult[ValidatedSetup]:
    topic, code = check_topic(req.topic_id, topics)
    if code:
        return NodeResult.fail("check_topic", code)
    diags = {"check_topic": StepDiagnostic(status="success")}

    errors = check_team(req.team_size, req.user_side, req.user_seat)
    if errors:
        return NodeResult.fail("check_team", errors[0], count=len(errors), diagnostics=diags)
    diags["check_team"] = StepDiagnostic(status="success")

    errors = check_rules(req.user_turn_seconds, req.interject_limit)
    if errors:
        return NodeResult.fail("check_rules", errors[0], count=len(errors), diagnostics=diags)
    diags["check_rules"] = StepDiagnostic(status="success")

    mode = resolve_mode(req.user_seat)
    diags["resolve_mode"] = StepDiagnostic(status="success")
    return NodeResult(status="success", diagnostics=diags, data=ValidatedSetup(
        topic_id=topic["topic_id"],
        topic_title=topic["title"],
        motion=topic["motion"],
        team_size=req.team_size,
        user_side=req.user_side,
        user_seat=req.user_seat,
        user_seat_id=None if req.user_seat is None else f"{req.user_side}-{req.user_seat}",
        mode=mode,
        seed=req.seed,
        user_turn_seconds=req.user_turn_seconds,
        interject_limit=req.interject_limit,
        owner=req.owner,
    ))
