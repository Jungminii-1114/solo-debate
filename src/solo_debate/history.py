"""Player history: one row per debate the signed-in player owns, read from the store. Pure, no LLM."""

from __future__ import annotations

from datetime import datetime, timedelta

from .contracts import DebateSession

ITEMS = ("logic", "evidence", "rebuttal", "delivery")


def history_rows(sessions: list[DebateSession]) -> list[dict]:
    """Judged debates where the player held a seat, oldest first."""
    rows = []
    for s in sorted(sessions, key=lambda x: x.created_at):
        if not s.judgment or not s.user_seat_id:
            continue
        j, me = s.judgment, s.user_side
        opp = "CON" if me == "PRO" else "PRO"
        result = "무" if j["winner"] == "DRAW" else ("승" if j["winner"] == me else "패")
        rows.append({
            "debate_id": s.debate_id, "created_at": s.created_at, "motion": s.motion,
            "side": me, "seat": s.user_seat_id, "result": result,
            "my_total": j["totals"][me], "opp_total": j["totals"][opp],
            **{k: j["team_scores"][me][k] for k in ITEMS},
            "feedback": j.get("user_feedback") or {},
        })
    return rows


def summary(rows: list[dict]) -> dict:
    n = len(rows)
    return {
        "games": n,
        "wins": sum(r["result"] == "승" for r in rows),
        "win_rate": (sum(r["result"] == "승" for r in rows) / n) if n else None,
        "avg_total": (sum(r["my_total"] for r in rows) / n) if n else None,
    }


def recent_count(sessions: list[DebateSession], now: datetime, hours: int = 24) -> int:
    """Debates created in the last `hours` (rolling window, so no timezone edge at midnight)."""
    return sum(s.created_at > now - timedelta(hours=hours) for s in sessions)


def unfinished(sessions: list[DebateSession]) -> list[DebateSession]:
    return [s for s in sorted(sessions, key=lambda x: x.created_at, reverse=True) if not s.judgment]
