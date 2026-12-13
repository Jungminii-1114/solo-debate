from datetime import timedelta

from solo_debate.contracts import SetupRequest
from solo_debate.history import history_rows, recent_count, summary, unfinished
from solo_debate.workflows.t01_setup import setup_debate


def judged(store, now, *, side, winner, pro, con, minutes):
    did = setup_debate(SetupRequest(topic_id=1, seed=1, user_side=side, owner="me@x.com"), store=store,
                       now=now + timedelta(minutes=minutes)).data.debate_id
    s = store.load(did)
    scores = lambda total: {"logic": total // 4, "evidence": total // 4, "rebuttal": total // 4, "delivery": total - 3 * (total // 4)}  # noqa: E731
    s.judgment = {"winner": winner, "totals": {"PRO": pro, "CON": con},
                  "team_scores": {"PRO": scores(pro), "CON": scores(con)}, "user_feedback": {"strength": "좋음"}}
    store.save(s.model_copy(update={"version": 1}), expected_version=0)
    return did


def test_rows_from_my_seat_and_summary(store, now):
    judged(store, now, side="CON", winner="PRO", pro=17, con=15, minutes=2)
    judged(store, now, side="PRO", winner="PRO", pro=18, con=14, minutes=1)
    judged(store, now, side="PRO", winner="DRAW", pro=16, con=16, minutes=3)
    setup_debate(SetupRequest(topic_id=1, seed=1, owner="me@x.com"), store=store, now=now)  # not judged yet
    sessions = store.list_owned("me@x.com")
    rows = history_rows(sessions)
    assert [(r["side"], r["result"], r["my_total"], r["opp_total"]) for r in rows] == [
        ("PRO", "승", 18, 14), ("CON", "패", 15, 17), ("PRO", "무", 16, 16)]  # oldest first
    assert summary(rows) == {"games": 3, "wins": 1, "win_rate": 1 / 3, "avg_total": (18 + 15 + 16) / 3}
    assert len(unfinished(sessions)) == 1
    assert summary([]) == {"games": 0, "wins": 0, "win_rate": None, "avg_total": None}


def test_recent_count_is_a_rolling_window(store, now):
    for minutes in (-24 * 60 - 1, -24 * 60 + 1, 0):
        setup_debate(SetupRequest(topic_id=1, seed=1, owner="me@x.com"), store=store, now=now + timedelta(minutes=minutes))
    assert recent_count(store.list_owned("me@x.com"), now) == 2
