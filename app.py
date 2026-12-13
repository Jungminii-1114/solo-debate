"""Streamlit surface (docs/architecture.md 3.2-3.3). State lives in the H-02 snapshot; session_state keeps only debate_id.

    uv run --env-file .env streamlit run app.py
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import streamlit as st

from solo_debate.config import INTERJECT_MAX_CHARS, USER_TURN_GRACE_SECONDS
from solo_debate.contracts import SetupRequest
from solo_debate.llm import GeminiAdapter, LLMError
from solo_debate.nodes.n03_resolve_next_turn import resolve_next_turn
from solo_debate.nodes.n07_accept_user_speech import interjection_open, interjections_left
from solo_debate.order import STAGE_LABELS
from solo_debate.store import DebateStore, load_topics
from solo_debate.workflows.t01_setup import setup_debate
from solo_debate.workflows.t02_turn_cycle import run_agent_turn, submit_interjection, submit_user_turn
from solo_debate.workflows.t03_judging import judge

RUBRIC_LABELS = {"logic": "논리", "evidence": "근거", "rebuttal": "반박", "delivery": "전달"}
FEEDBACK_LABELS = {"strength": "잘한 점", "improvement": "고칠 점", "try_sentence": "다음 토론에서 써 볼 문장"}


def now() -> datetime:
    return datetime.now(timezone.utc)


def store() -> DebateStore:
    if "store" not in st.session_state:  # tests put a tmp store here
        st.session_state["store"] = DebateStore()
    return st.session_state["store"]


def llm():
    if "llm" not in st.session_state:  # tests put a FakeAdapter here
        st.session_state["llm"] = GeminiAdapter.from_env()
    return st.session_state["llm"]


def fail(r) -> None:
    reasons = "; ".join(f"{k}: {v.reason}" for k, v in r.diagnostics.items() if v.reason)
    st.error(f"오류: {r.error_code} {reasons}")
    st.stop()


def landing() -> None:
    st.title("솔로 토론 아레나")
    st.caption("친구가 없어도 3:3 팀 토론. 나머지 5명과 사회자는 AI입니다.")
    topics = load_topics()
    playable = [t for t in topics if t["playable"]]
    for t in topics:
        if not t["playable"]:
            st.caption(f"준비 중 · {t['title']}")
    topic = st.radio("주제", playable, format_func=lambda t: t["motion"])
    side = st.radio("내 팀", ["PRO", "CON"], format_func={"PRO": "찬성", "CON": "반대"}.get, horizontal=True)
    seat = st.radio("내 자리", [1, 2, 3], format_func=lambda n: f"{n}번 토론자", horizontal=True)
    if st.button("토론 시작", type="primary"):
        r = setup_debate(SetupRequest(topic_id=topic["topic_id"], user_side=side, user_seat=seat), store=store(), now=now())
        if r.status == "error":
            fail(r)
        st.session_state["debate_id"] = r.data.debate_id
        st.rerun()


def speaker(session, seat: str) -> str:
    a = session.roster.get(seat)
    if seat == "MOD":
        return "사회자"
    who = "나" if a and a.controller == "human" else (a.name if a else seat)
    return f"{seat} · {who}" + (f" ({a.trait_label})" if a and a.trait_label else "")


def show_entry(session, e) -> None:
    with st.chat_message("user" if e.controller == "human" else "assistant"):
        tag = " · 시간 초과로 팀원이 대신 발언" if e.timed_out else ""
        st.markdown(f"**{speaker(session, e.seat)} — {STAGE_LABELS[e.stage]}**{tag}")
        st.write(e.text)


def show_judgment(session) -> None:
    j = session.judgment
    winner = {"PRO": "찬성 팀 승리", "CON": "반대 팀 승리", "DRAW": "무승부"}[j["winner"]]
    st.header(f"판정: {winner}")
    rows = [{"항목": RUBRIC_LABELS.get(k, k), "찬성": j["team_scores"]["PRO"][k], "반대": j["team_scores"]["CON"][k]}
            for k in j["team_scores"]["PRO"]]
    rows.append({"항목": "합계", "찬성": j["totals"]["PRO"], "반대": j["totals"]["CON"]})
    st.table(rows)
    st.write(j["summary"])
    if j.get("user_feedback"):
        st.subheader("나에게 주는 피드백")
        for k, v in j["user_feedback"].items():
            st.markdown(f"- **{FEEDBACK_LABELS.get(k, k)}**: {v}")
    if st.button("새 토론"):
        del st.session_state["debate_id"]
        st.rerun()


def debate(debate_id: str) -> None:
    session = store().load(debate_id)
    if session is None:
        del st.session_state["debate_id"]
        st.rerun()
    st.title(session.motion)
    with st.expander("참가자", expanded=session.cursor == 0):
        for a in session.roster.seats:
            st.write(speaker(session, a.seat))
    for e in session.transcript:
        show_entry(session, e)

    nt = resolve_next_turn(session, now()).data
    try:
        if nt.kind == "agent_turn":
            agent_turn(debate_id, session, nt)
        if nt.kind == "judge_ready":
            with st.spinner("사회자가 판정 중입니다..."):
                r = judge(debate_id, llm=llm(), store=store(), now=now())
            if r.status == "error":
                fail(r)
            st.rerun()
    except LLMError as e:
        st.error(f"설정 오류: {e.code} (GEMINI_API_KEY, GEMINI_MODEL 확인)")
        st.stop()

    if nt.kind == "user_turn":
        user_turn(debate_id, nt)
    elif session.judgment:
        show_judgment(session)


def pace_seconds(session) -> float:
    """Reading time before the next AI speech: about 30 chars/s, 5-15 s."""
    if "pace_s" in st.session_state:  # tests set 0
        return st.session_state["pace_s"]
    if not session.transcript:
        return 0
    return min(15.0, max(5.0, session.transcript[-1].final_char_count / 30))


def agent_turn(debate_id: str, session, nt) -> None:
    """Next AI speech starts by itself after a reading pause. The player may skip the pause or cut in."""
    nxt = f"{speaker(session, nt.slot.seat)} — {STAGE_LABELS[nt.slot.stage]}"
    can_cut_in = interjection_open(session, nt) is None
    left = interjections_left(session)

    if st.session_state.get("interjecting") and can_cut_in:
        with st.form("interject", clear_on_submit=True):
            text = st.text_area(f"끼어들기 (200자 이하, 이번 판 남은 횟수 {left}회)", max_chars=INTERJECT_MAX_CHARS)
            c1, c2 = st.columns(2)
            sent = c1.form_submit_button("끼어들기 제출", type="primary")
            cancel = c2.form_submit_button("취소")
        if sent or cancel:
            st.session_state["interjecting"] = False
            if sent:
                r = submit_interjection(debate_id, text, store=store(), now=now())
                if r.status == "error":
                    fail(r)
            st.rerun()
        return  # the debate waits while the player writes
    st.session_state["interjecting"] = False

    c1, c2 = st.columns(2)
    skip = c1.button(f"바로 다음: {nxt}")
    if can_cut_in and c2.button(f"끼어들기 (남은 {left}회)", type="primary"):
        st.session_state["interjecting"] = True
        st.rerun()
    if not skip:
        wait = pace_seconds(session)
        bar = st.progress(0.0, text=f"곧 다음 발언: {nxt}")
        steps = int(wait * 2)
        for i in range(steps):  # a click above interrupts this run and Streamlit reruns the script
            time.sleep(0.5)
            bar.progress((i + 1) / steps, text=f"곧 다음 발언: {nxt}")

    with st.chat_message("assistant"):
        st.markdown(f"**{nxt}**")
        box, buf = st.empty(), []
        r = run_agent_turn(debate_id, llm=llm(), store=store(), now=now(),
                           on_token=lambda t: (buf.append(t), box.write("".join(buf))))
        if r.status == "error":
            fail(r)
    st.rerun()


def user_turn(debate_id: str, nt) -> None:
    st.info(f"내 차례: {STAGE_LABELS[nt.slot.stage]} · 남은 시간 {nt.seconds_left}초 (500자 이하, 새로고침하면 갱신)")
    with st.form("speech", clear_on_submit=True):
        text = st.text_area("발언", max_chars=500, height=160)
        sent = st.form_submit_button("발언 제출", type="primary")
    # Shown only once N-07 will treat the turn as timed out; earlier an empty submit is just EMPTY_SPEECH.
    expired = now() > nt.deadline_at + timedelta(seconds=USER_TURN_GRACE_SECONDS)
    late = expired and st.button("시간 초과 처리 (팀원이 대신 발언)")
    if sent or late:
        try:
            r = submit_user_turn(debate_id, nt.slot.seat, "" if late else text, llm=llm(), store=store(), now=now())
        except LLMError as e:
            st.error(f"설정 오류: {e.code}")
            st.stop()
        if r.status == "error":
            fail(r)
        st.rerun()


st.set_page_config(page_title="솔로 토론 아레나")
if "debate_id" in st.session_state:
    debate(st.session_state["debate_id"])
else:
    landing()
