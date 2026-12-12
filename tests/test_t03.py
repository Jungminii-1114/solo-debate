import json

import pytest

from solo_debate.contracts import SetupRequest
from solo_debate.llm import FakeAdapter, LLMError
from solo_debate.workflows import t02_turn_cycle as t02
from solo_debate.workflows.t01_setup import setup_debate
from solo_debate.workflows.t03_judging import judge

GOOD = {"team_scores": {"PRO": {"logic": 4, "evidence": 3, "rebuttal": 4, "delivery": 4},
                        "CON": {"logic": 3, "evidence": 4, "rebuttal": 3, "delivery": 4}},
        "user_feedback": None, "summary": "총평"}
BAD = {**GOOD, "team_scores": {"PRO": GOOD["team_scores"]["PRO"], "CON": {**GOOD["team_scores"]["CON"], "delivery": 9}}}


@pytest.fixture
def ready(store, now):
    did = setup_debate(SetupRequest(topic_id=1, seed=1, user_seat=None), store=store, now=now).data.debate_id
    llm = FakeAdapter(["발언입니다.\n---MEMO---\n메모"] * 8)
    for _ in range(9):
        t02.run_agent_turn(did, llm=llm, store=store, now=now)
    return did


def test_one_call(ready, store, now):
    llm = FakeAdapter([json.dumps(GOOD)])
    r = judge(ready, llm=llm, store=store, now=now)
    assert r.status == "success" and r.outcome is None and r.data.llm_calls == 1 and r.data.winner == "PRO"
    s = store.load(ready)
    assert s.judgment["rubric_version"] == r.data.rubric_version and s.cursor == len(s.order)
    again = FakeAdapter([])
    r2 = judge(ready, llm=again, store=store, now=now)
    assert r2.outcome == "already_judged" and r2.data == r.data and again.calls == []


def test_fix_then_pass(ready, store, now):
    llm = FakeAdapter([json.dumps(BAD), json.dumps(GOOD)])
    r = judge(ready, llm=llm, store=store, now=now)
    assert r.outcome == "fixed" and r.data.llm_calls == 2 and r.data.fixed
    assert "CON.delivery out of range" in llm.calls[1]["user"]


def test_both_fail_saves_nothing(ready, store, now):
    r = judge(ready, llm=FakeAdapter([json.dumps(BAD), "not json"]), store=store, now=now)
    assert r.status == "error" and r.outcome == "judgment_invalid"
    assert store.load(ready).judgment is None


def test_llm_error_and_not_ready(ready, store, now):
    r = judge(ready, llm=FakeAdapter([LLMError("LLM_RATE_LIMITED")]), store=store, now=now)
    assert r.status == "error" and r.outcome == "LLM_RATE_LIMITED"
    did = setup_debate(SetupRequest(topic_id=1, seed=1), store=store, now=now).data.debate_id
    assert judge(did, llm=FakeAdapter([]), store=store, now=now).error_code == "NOT_JUDGE_READY"
