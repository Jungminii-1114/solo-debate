import json
from datetime import datetime, timedelta, timezone

from streamlit.testing.v1 import AppTest

from solo_debate.contracts import SetupRequest
from solo_debate.llm import FakeAdapter
from solo_debate.nodes.n11_validate_judgment import FEEDBACK
from solo_debate.store import load_topics
from solo_debate import topic_generator
from solo_debate.workflows import t02_turn_cycle as t02
from solo_debate.workflows.t01_setup import setup_debate
from test_n12_to_n15 import PAYLOAD

SPEECH = "발언입니다.\n---MEMO---\n팀 비밀"
JUDGED = json.dumps({**PAYLOAD, "user_feedback": {k: "좋았다" for k in FEEDBACK}})


def app(store, replies):
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.session_state["store"] = store
    at.session_state["llm"] = FakeAdapter(replies)
    at.session_state["pace_s"] = 0  # no reading pause in tests
    return at


def test_play_one_debate_as_pro1(store):
    at = app(store, [SPEECH] * 6 + [JUDGED])
    at.run()
    next(b for b in at.button if b.label == "토론 시작").click().run()  # 토론 시작 (topic 1, PRO, seat 1); AI turns then run until my turn
    spoken = []
    for _ in range(5):  # PRO-1 (me) speaks twice
        if at.header:
            break
        spoken.append(at.info[0].value)
        at.text_area[0].input("현금 없는 사회는 편리합니다.")
        at.button(key="FormSubmitter:speech-발언 제출").click().run()
    assert len(spoken) == 2 and "입론" in spoken[0] and "최종 발언" in spoken[1]
    assert not at.exception and not at.error
    assert at.header[0].value.startswith("판정")
    text = " ".join(m.value for m in at.markdown)
    assert "팀 비밀" not in text and "나에게 주는 피드백" in " ".join(s.value for s in at.subheader)
    assert at.session_state["llm"].replies == []


def test_interjection_form(store, now):
    did = setup_debate(SetupRequest(topic_id=1, user_seat=2, seed=1), store=store, now=now).data.debate_id
    pre = FakeAdapter([SPEECH] * 3)
    for _ in range(3):  # MOD, PRO-1, CON-1 -> my turn
        t02.run_agent_turn(did, llm=pre, store=store, now=now)
    t02.submit_user_turn(did, "PRO-2", "제 반론입니다.", llm=pre, store=store, now=now)
    t02.run_agent_turn(did, llm=pre, store=store, now=now)  # CON-2 -> window open
    at = app(store, [SPEECH] * 4 + [JUDGED])
    at.session_state["debate_id"] = did
    at.session_state["interjecting"] = True
    at.session_state["interject_until"] = datetime.now(timezone.utc) + timedelta(seconds=60)
    at.run()
    assert "남은 횟수 2회" in at.text_area[0].label
    assert "끼어들기 입력" in at.info[0].value
    at.text_area[0].input("그 수치는 출처가 없습니다.")
    at.button(key="FormSubmitter:interject-끼어들기 제출").click().run()
    assert not at.exception
    entries = store.load(did).transcript
    cut_in = [e for e in entries if e.stage == "interjection"]
    assert len(cut_in) == 1 and cut_in[0].seat == "PRO-2"
    assert entries.index(cut_in[0]) == 5  # right after CON-2, before PRO-3


def test_team_memo_panel_shows_own_team_and_saves_user_note(store, now):
    did = setup_debate(SetupRequest(topic_id=1, user_seat=2, seed=1), store=store, now=now).data.debate_id
    pre = FakeAdapter(["아군 발언.\n---MEMO---\n[팀원 요청] 우리 팀 요청", "상대 발언.\n---MEMO---\n상대 비밀"])
    for _ in range(3):  # MOD, PRO-1, CON-1 -> user PRO-2
        t02.run_agent_turn(did, llm=pre, store=store, now=now)
    at = app(store, [])
    at.session_state["debate_id"] = did
    at.session_state["team_memo_launcher"] = True
    at.run()
    rendered = " ".join(m.value for m in at.markdown)
    assert "우리 팀 요청" in rendered and "상대 비밀" not in rendered

    form = f"team_memo_{did}"
    at.selectbox(key=f"{form}_kind").select("opponent_summary")
    at.text_area(key=f"{form}_text").input("상대는 장애 시 현금이 필요하다고 주장했다.")
    at.button(key=f"FormSubmitter:{form}-메모 남기기").click().run()
    assert not at.exception and not at.error
    saved = store.load(did).team_memos["PRO"][-1]
    assert saved.seat == "PRO-2" and saved.kind == "opponent_summary"
    assert saved.memo in " ".join(m.value for m in at.markdown)
    assert at.text_area(key=f"{form}_text").value == ""


def test_preparation_opens_before_starting_without_llm_call(store):
    at = app(store, []).run()
    at.radio[1].set_value(next(t for t in load_topics() if t["topic_id"] == 2)).run()
    next(b for b in at.button if b.label == "준비 자료 보기").click().run()
    assert not at.exception
    assert "창구 축소와 무인화" in " ".join(m.value for m in at.markdown)
    assert "debate_id" not in at.session_state and at.session_state["llm"].calls == []


def test_gemini_draw_reuses_the_preview_in_the_debate(store, monkeypatch):
    monkeypatch.setattr(topic_generator, "choice", lambda topics: topics[0])
    pack = topic_generator.load_research_topics()[0]
    draft = {"motion": "신입 상담원에게 AI 보조 기능을 먼저 제공해야 하는가?",
             "questions": ["숙련도별로 어떤 지표를 비교할까?", "사람에게 넘길 문의는 어떻게 정할까?"]}
    at = app(store, [json.dumps(draft), SPEECH]).run()
    at.radio[0].set_value("Gemini 랜덤").run()
    next(b for b in at.button if b.label == "랜덤 주제 뽑기").click().run()
    assert not at.exception and "debate_id" not in at.session_state
    assert len(at.session_state["llm"].calls) == 1
    rendered = " ".join(m.value for m in at.markdown)
    assert pack["brief"]["background"] in rendered
    assert pack["brief"]["sources"][0]["url"] in rendered
    at.radio[1].set_value("CON").run()
    next(b for b in at.button if b.label == "토론 시작").click().run()
    assert not at.exception and not at.error
    session = store.load(at.session_state["debate_id"])
    assert session.motion == draft["motion"]
    assert session.topic_snapshot["brief"]["sources"] == pack["brief"]["sources"]
    assert pack["evidence"]["PRO"][0]["body"] in at.session_state["llm"].calls[-1]["user"]


def test_settings_reach_the_debate(store):
    at = app(store, [SPEECH] * 12)
    at.run()
    radio = {r.label: r for r in at.radio}
    radio["인원"].set_value(4).run()
    radio = {r.label: r for r in at.radio}
    radio["내 자리"].set_value(4)
    radio["난이도"].set_value("입문").run()
    sliders = {s.label: s for s in at.slider}
    assert sliders["내 발언 제한 시간 (초)"].value == 240  # preset fills the sliders
    sliders["끼어들기 횟수"].set_value(0).run()
    next(b for b in at.button if b.label == "토론 시작").click().run()
    assert not at.exception and not at.error
    s = store.load(at.session_state["debate_id"])
    assert (s.team_size, s.user_seat_id, s.user_turn_seconds, s.interject_limit) == (4, "PRO-4", 240, 0)
    assert at.session_state["pace_mode"] == "느리게"


def test_interjection_form_closes_after_its_time(store, now):
    did = setup_debate(SetupRequest(topic_id=1, user_seat=2, seed=1), store=store, now=now).data.debate_id
    pre = FakeAdapter([SPEECH] * 3)
    for _ in range(3):
        t02.run_agent_turn(did, llm=pre, store=store, now=now)
    t02.submit_user_turn(did, "PRO-2", "제 반론입니다.", llm=pre, store=store, now=now)
    t02.run_agent_turn(did, llm=pre, store=store, now=now)  # CON-2 -> window open
    at = app(store, [SPEECH] * 4 + [JUDGED])
    at.session_state["debate_id"] = did
    at.session_state["interjecting"] = True
    at.session_state["interject_until"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    at.run()
    assert not at.exception and not at.session_state["interjecting"]
    assert not [e for e in store.load(did).transcript if e.stage == "interjection"]  # debate moved on without it


def test_history_page_lists_my_judged_debates(store, now):
    from test_history import judged

    judged(store, now, side="PRO", winner="PRO", pro=18, con=14, minutes=1)
    judged(store, now, side="CON", winner="PRO", pro=17, con=15, minutes=2)
    at = app(store, [])
    at.session_state["owner"] = "me@x.com"
    at.run()
    next(b for b in at.button if b.label == "내 기록 보기").click().run()
    assert not at.exception
    assert at.header[0].value == "내 기록"
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["판정 완료"] == "2판" and metrics["승률"] == "50%"
    assert len(at.dataframe) == 1


def test_owner_is_saved_on_new_debate(store):
    at = app(store, [SPEECH] * 3)
    at.session_state["owner"] = "me@x.com"
    at.run()
    next(b for b in at.button if b.label == "토론 시작").click().run()
    assert store.load(at.session_state["debate_id"]).owner == "me@x.com"


def test_daily_debate_limit(store, monkeypatch):
    monkeypatch.setenv("DAILY_DEBATE_LIMIT", "2")
    real_now = datetime.now(timezone.utc)
    for ago in (timedelta(hours=25), timedelta(hours=1)):  # the 25 h old one is outside the window
        setup_debate(SetupRequest(topic_id=1, seed=1, owner="me@x.com"), store=store, now=real_now - ago)
    at = app(store, [])
    at.session_state["owner"] = "me@x.com"
    at.run()
    assert any("최근 24시간 1/2판" in c.value for c in at.caption)
    assert any(b.label == "토론 시작" for b in at.button)

    setup_debate(SetupRequest(topic_id=1, seed=1, owner="me@x.com"), store=store, now=real_now)
    at.run()
    assert "2판을 모두 썼어요" in at.warning[0].value
    assert not any(b.label == "토론 시작" for b in at.button)
    assert any(b.label == "내 기록 보기" for b in at.button)  # history stays reachable
