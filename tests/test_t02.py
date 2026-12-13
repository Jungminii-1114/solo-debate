import json
from datetime import timedelta

import pytest

from solo_debate.contracts import SetupRequest
from solo_debate.llm import FakeAdapter, LLMError
from solo_debate.store import load_topics
from solo_debate.workflows import t02_turn_cycle as t02
from solo_debate.workflows.t01_setup import setup_debate

REPLY = "상대 주장에는 허점이 있습니다.\n---MEMO---\n비용 쟁점 집중"


@pytest.fixture(autouse=True)
def fallback_topic(monkeypatch):
    topics = load_topics()
    for t in topics:
        t["fallback"] = {side: {s: f"{side} {s} 예비" for s in ("constructive", "rebuttal", "rerebuttal", "closing")}
                         for side in ("PRO", "CON")}
    monkeypatch.setattr(t02, "load_topics", lambda: topics)


def new(store, now, **kw):
    return setup_debate(SetupRequest(topic_id=1, seed=1, **kw), store=store, now=now).data.debate_id


def test_full_auto_debate(store, now):
    did = new(store, now, user_seat=None)
    llm = FakeAdapter([REPLY] * 8)
    streamed = []
    for _ in range(9):
        r = t02.run_agent_turn(did, llm=llm, store=store, now=now, on_token=streamed.append)
        assert r.status == "success"
    assert r.data.next_turn.kind == "judge_ready"
    s = store.load(did)
    assert s.cursor == 9 and s.version == 9 and len(s.transcript) == 9
    assert s.transcript[0].source == "template" and len(llm.calls) == 8
    assert "MEMO" not in "".join(streamed) and "비용 쟁점" not in "".join(streamed)


def test_memo_isolation(store, now):
    did = new(store, now, user_seat=None)
    llm = FakeAdapter(["PRO 발언.\n---MEMO---\nPRO비밀", "CON 발언.\n---MEMO---\nCON비밀"] * 4)
    for _ in range(9):
        t02.run_agent_turn(did, llm=llm, store=store, now=now)
    for c in llm.calls:
        own, other = ("PRO", "CON") if "찬성" in c["system"] else ("CON", "PRO")
        assert f"{other}비밀" not in c["user"]


def test_user_memo_reaches_only_teammates_without_advancing_turn(store, now):
    did = new(store, now)
    text = "다음 발언에서 대체 결제를 짚어 주세요."
    llm = FakeAdapter([
        "반대 입론.\n---MEMO---\n[전략] 반대 쪽 메모",
        "찬성 반론.\n---MEMO---\n[상대 발언 요약] 장애 때 결제가 어렵다.",
        REPLY,
    ])
    t02.run_agent_turn(did, llm=llm, store=store, now=now)
    before = store.load(did)
    assert t02.submit_team_memo(did, "  ", "request", store=store).error_code == "EMPTY_MEMO"
    result = t02.submit_team_memo(did, text, "request", store=store)
    assert result.status == "success"
    current = store.load(did)
    assert current.team_memos["PRO"] == [result.data] and not current.team_memos["CON"]
    assert current.transcript == before.transcript and current.turn_started_at == before.turn_started_at
    assert current.cursor == before.cursor and current.version == before.version + 1
    t02.submit_user_turn(did, "PRO-1", "제 입론입니다.", llm=llm, store=store, now=now)
    for _ in range(3):
        assert t02.run_agent_turn(did, llm=llm, store=store, now=now).status == "success"
    assert text not in llm.calls[0]["user"] and text not in llm.calls[2]["user"]
    assert f"PRO-1 [팀원 요청] {text}" in llm.calls[1]["user"]
    assert "반대 쪽 메모" not in llm.calls[1]["user"]
    current = store.load(did)
    assert current.team_memos["PRO"][-1].kind == "opponent_summary"
    assert current.team_memos["PRO"][-1].memo == "장애 때 결제가 어렵다."
    assert text not in " ".join(e.text for e in current.transcript)


def test_user_flow_and_timeout_proxy(store, now):
    did = new(store, now)  # user = PRO-1
    llm = FakeAdapter([REPLY] * 3)
    r = t02.run_agent_turn(did, llm=llm, store=store, now=now)
    assert r.data.next_turn.kind == "user_turn"
    assert t02.run_agent_turn(did, llm=llm, store=store, now=now).error_code == "NOT_AGENT_TURN"

    r = t02.submit_user_turn(did, "PRO-1", "저는 찬성합니다.", llm=llm, store=store, now=now + timedelta(seconds=10))
    assert r.status == "success" and r.data.entry.controller == "human"
    t02.run_agent_turn(did, llm=llm, store=store, now=now)  # CON-1

    # PRO-2 is AI, so walk to the user's closing slot (index 8) via AI turns
    for _ in range(5):
        t02.run_agent_turn(did, llm=FakeAdapter([REPLY]), store=store, now=now)
    s = store.load(did)
    assert s.cursor == 8 and s.turn_started_at == now
    late = now + timedelta(seconds=200)
    r = t02.submit_user_turn(did, "PRO-1", "늦은 발언", llm=FakeAdapter([REPLY]), store=store, now=late)
    assert r.outcome == "timed_out" and r.data.entry.timed_out and r.data.entry.proxy_by == "PRO-2"
    assert r.data.entry.seat == "PRO-1" and r.data.next_turn.kind == "judge_ready"


def test_llm_failure_uses_fallback(store, now):
    did = new(store, now, user_seat=None)
    t02.run_agent_turn(did, llm=None, store=store, now=now)
    r = t02.run_agent_turn(did, llm=FakeAdapter([LLMError("LLM_RATE_LIMITED")]), store=store, now=now)
    assert r.status == "partial" and r.data.fallback_used and r.data.entry.source == "fallback"


def test_stale_turn(store, now):
    did = new(store, now, user_seat=None)
    t02.run_agent_turn(did, llm=None, store=store, now=now)
    s = store.load(did)
    from solo_debate.nodes.n06_enforce_speech_rules import enforce_speech_rules
    from solo_debate.nodes.n08_commit_turn import commit_turn
    from solo_debate.contracts import SpeechDraft
    chk = enforce_speech_rules(SpeechDraft(seat="PRO-1", stage="constructive", speaker_seat="PRO-1", speech="a.",
                                           raw_char_count=2, source="llm"), []).data
    assert commit_turn(s, chk, expected_index=1, now=now, store=store).status == "success"
    assert commit_turn(s, chk, expected_index=1, now=now, store=store).error_code == "STALE_STATE"
    assert commit_turn(s, chk, expected_index=5, now=now, store=store).error_code == "STALE_TURN"


def test_interjection_window_and_limits(store, now):
    did = new(store, now, user_seat=2)  # me = PRO-2
    llm = FakeAdapter([REPLY] * 6)
    t02.run_agent_turn(did, llm=llm, store=store, now=now)  # MOD opening
    t02.run_agent_turn(did, llm=llm, store=store, now=now)  # PRO-1 (my team)
    assert t02.submit_interjection(did, "잠깐", store=store, now=now).error_code == "NOT_AFTER_OPPONENT"
    t02.run_agent_turn(did, llm=llm, store=store, now=now)  # CON-1, next is my turn
    assert t02.submit_interjection(did, "잠깐", store=store, now=now).error_code == "NOT_INTERJECT_TIME"
    t02.submit_user_turn(did, "PRO-2", "제 반론입니다.", llm=llm, store=store, now=now)
    t02.run_agent_turn(did, llm=llm, store=store, now=now)  # CON-2, next PRO-3 (AI): window open
    assert t02.submit_interjection(did, "가" * 201, store=store, now=now).error_code == "TOO_LONG"
    r = t02.submit_interjection(did, "그 수치는 출처가 없습니다.", store=store, now=now)
    assert r.status == "success" and r.data.stage == "interjection" and r.data.seat == "PRO-2"
    s = store.load(did)
    assert s.cursor == 5 and s.transcript[-1].index == 4  # order untouched; tied to CON-2's speech
    assert t02.submit_interjection(did, "한 번 더", store=store, now=now).error_code == "NOT_AFTER_OPPONENT"
    t02.run_agent_turn(did, llm=llm, store=store, now=now)  # PRO-3 sees the interjection
    assert "그 수치는 출처가 없습니다." in llm.calls[-1]["user"]
    t02.run_agent_turn(did, llm=llm, store=store, now=now)  # CON-3, next CON-1 closing (AI)
    assert t02.submit_interjection(did, "두 번째", store=store, now=now).status == "success"
    t02.run_agent_turn(did, llm=llm, store=store, now=now)  # CON-1 closing, next PRO-1 closing (AI)
    assert t02.submit_interjection(did, "세 번째", store=store, now=now).error_code == "INTERJECT_LIMIT"


def test_custom_turn_seconds_and_interject_limit(store, now):
    did = new(store, now, user_seat=2, user_turn_seconds=60, interject_limit=0)
    llm = FakeAdapter([REPLY] * 6)
    for _ in range(3):  # opening, PRO-1, CON-1 -> my turn
        r = t02.run_agent_turn(did, llm=llm, store=store, now=now)
    assert r.data.next_turn.kind == "user_turn" and r.data.next_turn.seconds_left == 60
    t02.submit_user_turn(did, "PRO-2", "제 반론입니다.", llm=llm, store=store, now=now)
    t02.run_agent_turn(did, llm=llm, store=store, now=now)  # CON-2: window would be open with the default limit
    assert t02.submit_interjection(did, "잠깐", store=store, now=now).error_code == "INTERJECT_LIMIT"


def test_old_snapshot_without_settings_loads(store, now):
    did = new(store, now)
    path = store.root / f"{did}.json"
    data = json.loads(path.read_text())
    del data["user_turn_seconds"], data["interject_limit"]
    path.write_text(json.dumps(data))
    s = store.load(did)
    assert s.user_turn_seconds == 120 and s.interject_limit == 2
