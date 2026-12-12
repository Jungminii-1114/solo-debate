"""N-11 validate_judgment (docs/small-nodes/N-11.md). Pure. Totals and winner are computed here, never by the LLM.

check_schema is the shared yardstick: T-04 (A/B) imports it so A and B are judged by the same rules.
"""

from __future__ import annotations

from ..contracts import Judgment, NodeResult, Penalty, RawJudgment, StepDiagnostic

ITEMS = ("logic", "evidence", "rebuttal", "delivery")
FEEDBACK = ("strength", "improvement", "try_sentence")


def check_schema(payload: dict, has_user: bool) -> list[str]:
    errors = []
    scores = payload.get("team_scores")
    scores = scores if isinstance(scores, dict) else {}
    for team in ("PRO", "CON"):
        team_scores = scores.get(team)
        if not isinstance(team_scores, dict):
            errors.append(f"team_scores.{team} missing")
            continue
        for item in ITEMS:
            v = team_scores.get(item)
            if v is None:
                errors.append(f"{team}.{item} missing")
            elif type(v) is not int or not 1 <= v <= 5:  # type() excludes bool and 4.0
                errors.append(f"{team}.{item} out of range")
    if has_user:
        fb = payload.get("user_feedback")
        fb = fb if isinstance(fb, dict) else {}
        errors += [f"user_feedback.{k} empty" for k in FEEDBACK if not (isinstance(fb.get(k), str) and fb[k].strip())]
    summary = payload.get("summary")
    if not (isinstance(summary, str) and summary.strip()):
        errors.append("summary empty")
    return errors


def apply_penalty(scores: dict, user_team: str, flags: list[int]) -> tuple[dict, list[Penalty]]:
    scores = {t: dict(v) for t, v in scores.items()}
    if not any(f > 0 for f in flags):
        return scores, []
    scores[user_team]["delivery"] = max(1, scores[user_team]["delivery"] - 1)
    return scores, [Penalty(team=user_team)]


def decide_winner(totals: dict, scores: dict) -> tuple[str, str | None]:
    if totals["PRO"] != totals["CON"]:
        return ("PRO" if totals["PRO"] > totals["CON"] else "CON"), None
    pro, con = scores["PRO"]["rebuttal"], scores["CON"]["rebuttal"]
    if pro != con:
        return ("PRO" if pro > con else "CON"), "rebuttal"
    return "DRAW", "draw"


def validate_judgment(raw: RawJudgment, *, has_user: bool, user_team: str | None,
                      user_safety_flags: list[int]) -> NodeResult[Judgment]:
    errors = check_schema(raw.payload, has_user)
    fatal = [e for e in errors if not e.startswith("user_feedback.")]
    if fatal:
        r = NodeResult.fail("check_schema", "JUDGMENT_INVALID", reason=";".join(errors), count=len(errors))
        r.outcome = "judgment_invalid"
        return r

    picked = {t: {i: raw.payload["team_scores"][t][i] for i in ITEMS} for t in ("PRO", "CON")}
    scores, penalties = apply_penalty(picked, user_team, user_safety_flags) if has_user else (picked, [])
    totals = {t: sum(scores[t].values()) for t in scores}
    winner, tiebreak = decide_winner(totals, scores)
    feedback_ok = has_user and not errors
    judgment = Judgment(
        team_scores=scores, totals=totals, winner=winner, tiebreak=tiebreak, penalties=penalties,
        user_feedback={k: raw.payload["user_feedback"][k] for k in FEEDBACK} if feedback_ok else None,
        rationale=raw.payload.get("rationale") if isinstance(raw.payload.get("rationale"), dict) else None,
        summary=raw.payload["summary"], rubric_version=raw.rubric_version, fixed=raw.is_fix_attempt,
        schema_errors=errors)
    diags = {"check_schema": StepDiagnostic(status="success" if not errors else "failed",
                                            reason=";".join(errors) or None, count=len(errors))}
    if errors:
        return NodeResult(status="partial", outcome="feedback_missing", diagnostics=diags, data=judgment)
    return NodeResult(status="success", diagnostics=diags, data=judgment)
