import asyncio
import json

import mcp_server as srv
from solo_debate.llm import FakeAdapter
from test_n12_to_n15 import PAYLOAD

SPEECH = "발언입니다.\n---MEMO---\n메모"


def _use(store, replies):
    srv.store, srv._llm = store, FakeAdapter(replies)


def test_tools_registered():
    names = {t.name for t in asyncio.run(srv.mcp.list_tools())}
    assert names == {"create_debate", "get_state", "run_agent_turn", "submit_speech", "get_evidence", "judge_debate", "interject"}


def test_ai_only_debate_to_judgment(store):
    _use(store, [SPEECH] * 8 + [json.dumps(PAYLOAD)])  # MOD opening is a template, no LLM call
    d = srv.create_debate(topic_id=1, user_seat=None)
    assert d["ok"] and len(d["order"]) == 10
    did, nt = d["debate_id"], d["next_turn"]
    while nt["kind"] == "agent_turn":
        t = srv.run_agent_turn(did)
        assert t["ok"] and "---MEMO---" not in t["text"]
        nt = t["next_turn"]
    assert nt["kind"] == "judge_ready" and srv.get_state(did)["next_turn"]["kind"] == "judge_ready"
    j = srv.judge_debate(did)
    assert j["ok"] and j["winner"] in ("PRO", "CON", "DRAW")
    assert srv.judge_debate(did) == j  # stored verdict, no extra LLM call
    assert srv._llm.replies == [] and json.loads(srv.transcript(did))


def test_user_turn_and_errors(store):
    _use(store, [SPEECH])
    d = srv.create_debate(topic_id=1)
    did = d["debate_id"]
    assert srv.run_agent_turn(did)["next_turn"]["kind"] == "user_turn"  # MOD opening, then PRO-1 user
    assert srv.run_agent_turn(did)["ok"] is False
    assert srv.submit_speech(did, "PRO-1", "가" * 501)["ok"] is False
    s = srv.submit_speech(did, "PRO-1", "현금 없는 사회는 편리합니다.")
    assert s["ok"] and s["accepted"] and s["next_turn"]["kind"] == "agent_turn"
    assert srv.interject(did, "잠깐")["error_code"] == "NOT_AFTER_OPPONENT"
    assert srv.get_state("dbt_none")["error_code"] == "DEBATE_NOT_FOUND"
    assert srv.create_debate(topic_id=99)["ok"] is False
    assert srv.get_evidence(1, "XX")["ok"] is False and srv.get_evidence(1, "PRO")["ok"]


def test_missing_key_is_reported_not_raised(store, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    srv.store, srv._llm = store, None
    did = srv.create_debate(topic_id=1, user_seat=None)["debate_id"]
    assert srv.run_agent_turn(did) == {"ok": False, "error_code": "CONFIG_MISSING",
                                       "message": "GEMINI_API_KEY, GEMINI_MODEL 확인"}
