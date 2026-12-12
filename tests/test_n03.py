from datetime import timedelta

from solo_debate.contracts import SetupRequest
from solo_debate.nodes.n03_resolve_next_turn import resolve_next_turn
from solo_debate.workflows.t01_setup import setup_debate


def make(store, now, **kw):
    r = setup_debate(SetupRequest(topic_id=1, seed=1, **kw), store=store, now=now)
    return store.load(r.data.debate_id)


def test_opening(store, now):
    nt = resolve_next_turn(make(store, now), now).data
    assert nt.kind == "agent_turn" and nt.is_opening and nt.remaining_slots == 10


def test_user_turn_deadline(store, now):
    s = make(store, now).model_copy(update={"cursor": 1, "turn_started_at": now})
    nt = resolve_next_turn(s, now + timedelta(seconds=30)).data
    assert nt.kind == "user_turn" and nt.slot.seat == "PRO-1"
    assert nt.deadline_at == now + timedelta(seconds=120) and nt.seconds_left == 90
    late = resolve_next_turn(s, now + timedelta(seconds=500)).data
    assert late.seconds_left == 0


def test_closing_then_judge(store, now):
    s = make(store, now)
    assert resolve_next_turn(s.model_copy(update={"cursor": 8, "turn_started_at": now}), now).data.kind == "user_turn"
    assert resolve_next_turn(s.model_copy(update={"cursor": 9}), now).data.kind == "judge_ready"
    assert resolve_next_turn(s.model_copy(update={"judgment": {"x": 1}}), now).data.kind == "finished"


def test_4v4_order(store, now):
    s = make(store, now, team_size=4, user_seat=None)
    assert len(s.order) == 12
    nt = resolve_next_turn(s.model_copy(update={"cursor": 5}), now).data
    assert (nt.slot.seat, nt.slot.stage, nt.kind) == ("PRO-4", "rebuttal", "agent_turn")


def test_auto_all_agent(store, now):
    s = make(store, now, user_seat=None)
    kinds = {resolve_next_turn(s.model_copy(update={"cursor": i}), now).data.kind for i in range(1, 9)}
    assert kinds == {"agent_turn"}


def test_corrupt_states(store, now):
    s = make(store, now)
    assert resolve_next_turn(s.model_copy(update={"cursor": 42}), now).error_code == "STATE_CORRUPT"
    assert resolve_next_turn(s.model_copy(update={"cursor": 1}), now).error_code == "STATE_CORRUPT"
