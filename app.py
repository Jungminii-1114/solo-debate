"""Streamlit surface (docs/architecture.md 3.2-3.3). Debate state lives in the H-02 snapshot.

    uv run --env-file .env streamlit run app.py
"""

from __future__ import annotations

import math
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import streamlit as st

import ui
from solo_debate.config import (DAILY_DEBATE_LIMIT, GENERATED_TOPIC_ID, INTERJECT_LIMIT_RANGE, INTERJECT_MAX_CHARS, USER_TURN_GRACE_SECONDS,
                                USER_TURN_SECONDS_RANGE)
from solo_debate.contracts import TEAM_MEMO_LABELS, DebateSession, SetupRequest
from solo_debate.llm import GeminiAdapter, LLMError
from solo_debate.nodes.n03_resolve_next_turn import resolve_next_turn
from solo_debate.nodes.n07_accept_user_speech import interjection_open, interjections_left
from solo_debate.order import STAGE_LABELS
from solo_debate.history import history_rows, recent_count, summary, unfinished
from solo_debate.store import DebateStore, load_topics, make_store
from solo_debate.topic_generator import generate_topic
from solo_debate.workflows.t01_setup import setup_debate
from solo_debate.workflows.t02_turn_cycle import run_agent_turn, submit_interjection, submit_team_memo, submit_user_turn
from solo_debate.workflows.t03_judging import judge

RUBRIC_LABELS = {"logic": "논리", "evidence": "근거", "rebuttal": "반박", "delivery": "전달"}
KST = ZoneInfo("Asia/Seoul")
FEEDBACK_LABELS = {"strength": "잘한 점", "improvement": "고칠 점", "try_sentence": "다음 토론에서 써 볼 문장"}


def now() -> datetime:
    return datetime.now(timezone.utc)


@st.cache_resource
def shared_store():
    return make_store()  # Postgres if DATABASE_URL is set, else runs/ files


def store() -> DebateStore:
    if "store" not in st.session_state:  # tests put a tmp store here
        st.session_state["store"] = shared_store()
    return st.session_state["store"]


def auth_enabled() -> bool:
    try:
        return "auth" in st.secrets
    except Exception:  # no secrets file (local run)
        return False


def owner() -> str | None:
    """Whose records these are: the Google account when login is configured, else one local player."""
    if "owner" in st.session_state:  # tests set this
        return st.session_state["owner"]
    if auth_enabled():
        return st.user.email if st.user.is_logged_in else None
    # Without login, only a local run gets one shared history; a public deployment would mix strangers' records.
    host = urlparse(st.context.url or "").hostname
    return "local" if host in ("localhost", "127.0.0.1", None) else None


def debate_limit() -> int | None:
    """Per-player cap on new debates. On by default only with login, i.e. the public deployment."""
    if os.environ.get("DAILY_DEBATE_LIMIT"):
        return int(os.environ["DAILY_DEBATE_LIMIT"])
    return DAILY_DEBATE_LIMIT if auth_enabled() else None


def account_bar() -> None:
    c1, c2 = st.columns([3, 1])
    me = owner()
    if auth_enabled():
        if me:
            c1.caption(f"로그인: {me}")
            c2.button("로그아웃", on_click=st.logout)
        else:
            c1.caption("로그인하면 토론 기록과 점수 변화가 저장됩니다.")
            c2.button("Google 로그인", on_click=st.login, type="primary")
    if me and st.button("내 기록 보기", icon=":material/insights:"):
        st.session_state["view"] = "history"
        st.rerun()


def llm():
    if "llm" not in st.session_state:  # tests put a FakeAdapter here
        st.session_state["llm"] = GeminiAdapter.from_env()
    return st.session_state["llm"]


def fail(r) -> None:
    reasons = "; ".join(f"{k}: {v.reason}" for k, v in r.diagnostics.items() if v.reason)
    st.error(f"오류: {r.error_code} {reasons}")
    st.stop()


@st.dialog("토론 준비 자료", width="large")
def show_preparation(topic: dict) -> None:
    ui.preparation(topic)


def draw_topic(playable: list[dict]) -> dict | None:
    topic = st.session_state.get("generated_topic")
    if topic and not topic["brief"].get("sources"):
        st.session_state.pop("generated_topic")
        topic = None
    if st.button("다른 주제 뽑기" if topic else "랜덤 주제 뽑기", icon=":material/shuffle:"):
        recent = st.session_state.get("recent_random_motions", [])
        known = [text for preset in playable for text in (preset["title"], preset["motion"])]
        try:
            with st.spinner("논제와 한 페이지 준비 자료를 만드는 중…"):
                topic = generate_topic(llm(), recent_topics=known + recent)
        except LLMError as exc:
            if exc.code == "CONFIG_MISSING":
                st.error("랜덤 주제를 뽑으려면 Gemini API 설정이 필요해요.")
            elif exc.code == "LLM_RATE_LIMITED":
                st.warning("Gemini 호출 한도에 도달했어요. 잠시 후 다시 뽑거나 직접 선택해 주세요.")
            else:
                st.warning("새 논제와 자료를 준비하지 못했어요. 다시 뽑거나 직접 선택해 주세요.")
        else:
            st.session_state["generated_topic"] = topic
            st.session_state["recent_random_motions"] = (recent + [topic["title"], topic["motion"]])[-16:]
            show_preparation(topic)
    if topic is not None:
        st.text(topic["motion"])
    return topic


PRESETS = {  # seconds per user turn, interjections per debate, reading pace
    "입문": {"seconds": 240, "interjects": 3, "pace": "느리게"},
    "표준": {"seconds": 120, "interjects": 2, "pace": "보통"},
    "실전": {"seconds": 60, "interjects": 1, "pace": "빠르게"},
}
PACE = {"느리게": 1.6, "보통": 1.0, "빠르게": 0.5, "직접 넘기기": None}  # multiplier on the reading pause


def debate_settings() -> dict:
    with st.expander("토론 설정", icon=":material/tune:"):
        name = st.radio("난이도", list(PRESETS), index=1, horizontal=True,
                        help="고르면 아래 값이 바뀝니다. 아래에서 직접 다시 조절할 수 있습니다.")
        p = PRESETS[name]
        lo, hi = USER_TURN_SECONDS_RANGE
        seconds = st.slider("내 발언 제한 시간 (초)", lo, hi, p["seconds"], step=30)
        lo, hi = INTERJECT_LIMIT_RANGE
        interjects = st.slider("끼어들기 횟수", lo, hi, p["interjects"])
        pace = st.radio("AI 발언 사이 읽는 시간", list(PACE), index=list(PACE).index(p["pace"]), horizontal=True,
                        help="직접 넘기기: 버튼을 눌러야 다음 AI가 말합니다.")
    return {"seconds": seconds, "interjects": interjects, "pace": pace}


def landing() -> None:
    topics = load_topics()
    playable = [t for t in topics if t["playable"]]
    ui.hero([t["title"] for t in topics if not t["playable"]])
    account_bar()
    me = owner()
    if auth_enabled() and not me:
        st.info("로그인한 뒤 토론을 시작할 수 있어요.")
        return
    limit = debate_limit()
    if limit is not None and me:
        # shortcut: counts by loading the player's debates; add a COUNT query if one player has hundreds.
        used = recent_count(store().list_owned(me), now())
        if used >= limit:
            st.warning(f"최근 24시간 동안 만들 수 있는 토론 {limit}판을 모두 썼어요. 시간이 지나면 다시 시작할 수 있습니다.")
            return
        st.caption(f"최근 24시간 {used}/{limit}판 사용")
    mode = st.radio("주제 방식", ("직접 선택", "Gemini 랜덤"), horizontal=True)
    topic = (
        st.radio("주제", playable, format_func=lambda t: t["motion"])
        if mode == "직접 선택" else draw_topic(playable)
    )
    side = st.radio("내 팀", ["PRO", "CON"], format_func={"PRO": "찬성", "CON": "반대"}.get, horizontal=True)
    size = st.radio("인원", [3, 4], format_func=lambda n: f"{n}:{n}", horizontal=True)
    seat = st.radio("내 자리", list(range(1, size + 1)), format_func=lambda n: f"{n}번 토론자", horizontal=True)
    rules = debate_settings()
    actions = st.columns(2)
    if actions[0].button("토론 시작", type="primary", disabled=topic is None) and topic is not None:
        generated = topic["topic_id"] == GENERATED_TOPIC_ID
        request = SetupRequest(topic_id=topic["topic_id"], team_size=size, user_side=side, user_seat=seat,
                               user_turn_seconds=rules["seconds"], interject_limit=rules["interjects"], owner=owner())
        st.session_state["pace_mode"] = rules["pace"]
        r = setup_debate(request, store=store(), now=now(), topics=[topic] if generated else None)
        if r.status == "error":
            fail(r)
        st.session_state["debate_id"] = r.data.debate_id
        if generated:
            st.session_state.pop("generated_topic", None)
        st.rerun()
    if actions[1].button("준비 자료 보기", icon=":material/article:", disabled=topic is None) and topic is not None:
        show_preparation(topic)


def speaker(session, seat: str) -> str:
    a = session.roster.get(seat)
    if seat == "MOD":
        return "사회자"
    who = "나" if a and a.controller == "human" else (a.name if a else seat)
    return f"{seat} · {who}" + (f" ({a.trait_label})" if a and a.trait_label else "")


def show_entry(session, e) -> None:
    a = session.roster.get(e.seat)
    ui.html(ui.speech_html(side=e.seat.split("-")[0], name=a.name if a else "", who=speaker(session, e.seat),
                           stage=STAGE_LABELS[e.stage], text=e.text, me=e.controller == "human",
                           cut=e.stage == "interjection", tags=("시간 초과 · 팀원이 대신 발언",) if e.timed_out else ()))


def save_team_memo(debate_id: str, kind_key: str, text_key: str, result_key: str) -> None:
    result = submit_team_memo(debate_id, st.session_state[text_key] or "", st.session_state[kind_key], store=store())
    if result.status == "success":
        st.session_state[text_key] = ""
    st.session_state[result_key] = result.error_code or "saved"


def show_team_memos(session: DebateSession, *, pauses_turn: bool) -> bool:
    if session.user_seat_id is None:
        return False
    panel = st.popover("팀 메모", icon=":material/sticky_note_2:", key="team_memo_launcher", on_change="rerun")
    if not panel.open:
        return False

    form_key = f"team_memo_{session.debate_id}"
    kind_key, text_key, result_key = (f"{form_key}_{suffix}" for suffix in ("kind", "text", "result"))
    notes = session.team_memos.get(session.user_side, [])
    other_side = "CON" if session.user_side == "PRO" else "PRO"
    recent = next((entry for entry in reversed(session.transcript) if entry.seat.startswith(other_side + "-")), None)
    with panel, st.container(key="team_memo_board"):
        st.markdown("**우리 팀 메모**")
        if pauses_turn:
            st.caption("메모를 닫으면 토론이 이어져요.")
        if notes:
            with st.container(key="team_memo_entries", gap="xsmall"):
                for memo in reversed(notes):
                    member = session.roster.get(memo.seat)
                    author = "나" if memo.seat == session.user_seat_id else f"{member.name if member else memo.seat} · AI"
                    ui.memo_card(author, TEAM_MEMO_LABELS[memo.kind], memo.memo)
        else:
            st.caption("아직 팀 메모가 없어요.")
        if recent is not None:
            with st.expander("최근 상대 발언"):
                ui.memo_card(speaker(session, recent.seat), STAGE_LABELS[recent.stage], recent.text)
        with st.form(form_key, border=False, enter_to_submit=False):
            st.selectbox("메모 유형", ("request", "opponent_summary", "strategy"), format_func=TEAM_MEMO_LABELS.__getitem__,
                         key=kind_key, persist_state="page")
            st.text_area("메모 내용", key=text_key, height=100, persist_state="page",
                         placeholder="팀원에게 부탁할 내용이나 상대가 말한 핵심을 적어 보세요.")
            st.form_submit_button("메모 남기기", on_click=save_team_memo,
                                  args=(session.debate_id, kind_key, text_key, result_key), type="primary")
        result = st.session_state.pop(result_key, None)
        if result == "saved":
            st.caption("팀 메모를 저장했어요.")
        elif result == "EMPTY_MEMO":
            st.warning("메모 내용을 입력해 주세요.")
        elif result:
            st.error("메모를 저장하지 못했어요. 다시 시도해 주세요.")
    return True


def show_judgment(session) -> None:
    j = session.judgment
    winner = {"PRO": "찬성 팀 승리", "CON": "반대 팀 승리", "DRAW": "무승부"}[j["winner"]]
    st.header(f"판정: {winner}")
    ui.verdict(j, RUBRIC_LABELS)
    if st.session_state.get("celebrated") != session.debate_id:
        st.session_state["celebrated"] = session.debate_id
        st.balloons()
    if j.get("user_feedback"):
        st.subheader("나에게 주는 피드백")
        ui.feedback(j["user_feedback"], FEEDBACK_LABELS)
    if st.button("새 토론"):
        del st.session_state["debate_id"]
        st.rerun()


def debate(debate_id: str) -> None:
    session = store().load(debate_id)
    if session is None:
        del st.session_state["debate_id"]
        st.rerun()
    ui.stage_banner(session.motion, session.roster)
    if "pace_mode" not in st.session_state:
        st.session_state["pace_mode"] = "보통"
    # Rendered on every debate run so Streamlit keeps the widget value across user turns.
    st.radio("AI 발언 사이 읽는 시간", list(PACE), key="pace_mode", horizontal=True)
    for e in session.transcript:
        show_entry(session, e)

    nt = resolve_next_turn(session, now()).data
    pauses_turn = nt.kind in ("agent_turn", "judge_ready")
    if show_team_memos(session, pauses_turn=pauses_turn) and pauses_turn:
        return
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


INTERJECT_SECONDS = 60  # the debate is paused while the cut-in form is open, so it closes by itself


@st.fragment(run_every=1)
def countdown(label: str, deadline: datetime, *, grace: float = 0, on_expire=None) -> None:
    """Live remaining time. Reruns only itself every second; once past deadline+grace it reruns the page once."""
    left = (deadline - now()).total_seconds()
    (st.warning if left <= 10 else st.info)(f"{label} · 남은 시간 {max(0, math.ceil(left))}초")
    tag = f"{label}@{deadline.isoformat()}"
    if left < -grace and st.session_state.get("expired") != tag:
        st.session_state["expired"] = tag
        if on_expire:
            on_expire()
        st.rerun(scope="app")


def pace_seconds(session) -> float | None:
    """Reading time before the next AI speech: about 30 chars/s, 5-15 s, scaled by the chosen pace.
    None means the player advances by hand."""
    if "pace_s" in st.session_state:  # tests set 0
        return st.session_state["pace_s"]
    factor = PACE.get(st.session_state.get("pace_mode", "보통"), 1.0)
    if factor is None:
        return None
    if not session.transcript:
        return 0
    return factor * min(15.0, max(5.0, session.transcript[-1].final_char_count / 30))


def agent_turn(debate_id: str, session, nt) -> None:
    """Next AI speech starts by itself after a reading pause. The player may skip the pause or cut in."""
    nxt = f"{speaker(session, nt.slot.seat)} — {STAGE_LABELS[nt.slot.stage]}"
    can_cut_in = interjection_open(session, nt) is None
    left = interjections_left(session)

    until = st.session_state.get("interject_until")
    if st.session_state.get("interjecting") and can_cut_in and until and now() < until:
        countdown("끼어들기 입력", until, on_expire=lambda: st.session_state.update(interjecting=False))
        with st.form("interject", clear_on_submit=True):
            text = st.text_area(f"끼어들기 ({INTERJECT_MAX_CHARS}자 이하, 이번 판 남은 횟수 {left}회)", max_chars=INTERJECT_MAX_CHARS)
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
    manual = pace_seconds(session) is None
    skip = c1.button(f"{'다음 발언' if manual else '바로 다음'}: {nxt}", type="primary" if manual else "secondary")
    if can_cut_in and c2.button(f"끼어들기 (남은 {left}회)", type="primary"):
        st.session_state["interjecting"] = True
        st.session_state["interject_until"] = now() + timedelta(seconds=INTERJECT_SECONDS)
        st.rerun()
    if not skip and manual:
        return  # waits for the button
    if not skip:
        wait = pace_seconds(session)
        bar = st.progress(0.0, text=f"곧 다음 발언: {nxt}")
        steps = int(wait * 2)
        for i in range(steps):  # a click above interrupts this run and Streamlit reruns the script
            time.sleep(0.5)
            bar.progress((i + 1) / steps, text=f"곧 다음 발언: {nxt}")

    a = session.roster.get(nt.slot.seat)
    card = lambda text, typing: ui.speech_html(side=nt.slot.seat.split("-")[0], name=a.name if a else "",  # noqa: E731
                                               who=speaker(session, nt.slot.seat), stage=STAGE_LABELS[nt.slot.stage],
                                               text=text, typing=typing)
    box, buf = st.empty(), []
    box.markdown(card("", True), unsafe_allow_html=True)
    r = run_agent_turn(debate_id, llm=llm(), store=store(), now=now(),
                       on_token=lambda t: (buf.append(t), box.markdown(card("".join(buf), True), unsafe_allow_html=True)))
    if r.status == "error":
        if r.error_code == "STALE_STATE":
            st.rerun()
        fail(r)
    st.rerun()


def user_turn(debate_id: str, nt) -> None:
    countdown(f"내 차례: {STAGE_LABELS[nt.slot.stage]} (500자 이하)", nt.deadline_at, grace=USER_TURN_GRACE_SECONDS)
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


def history() -> None:
    st.header("내 기록")
    if st.button("← 돌아가기"):
        st.session_state.pop("view", None)
        st.rerun()
    sessions = store().list_owned(owner())
    for s in unfinished(sessions)[:5]:
        if st.button(f"이어하기 · {s.created_at.astimezone(KST):%m/%d %H:%M} · {s.motion[:30]}", key=f"resume-{s.debate_id}"):
            st.session_state.pop("view", None)
            st.session_state["debate_id"] = s.debate_id
            st.rerun()
    rows = history_rows(sessions)
    if not rows:
        st.info("판정까지 끝난 토론이 아직 없습니다.")
        return
    sm = summary(rows)
    c = st.columns(3)
    c[0].metric("판정 완료", f"{sm['games']}판")
    c[1].metric("승률", f"{sm['win_rate']:.0%}", f"{sm['wins']}승")
    c[2].metric("우리 팀 평균 점수", f"{sm['avg_total']:.1f} / 20")
    st.subheader("점수 변화")
    games = list(range(1, len(rows) + 1))
    st.line_chart({"판": games, **{RUBRIC_LABELS[k]: [r[k] for r in rows] for k in RUBRIC_LABELS}},
                  x="판", x_label="판", y_label="우리 팀 항목 점수 (1~5)")
    st.line_chart({"판": games, "우리 팀 합계": [r["my_total"] for r in rows], "상대 팀 합계": [r["opp_total"] for r in rows]},
                  x="판", x_label="판", y_label="팀 합계 (4~20)")
    st.subheader("판별 기록")
    st.dataframe([{"날짜": f"{r['created_at'].astimezone(KST):%Y-%m-%d %H:%M}", "논제": r["motion"],
                   "자리": r["seat"], "결과": r["result"], "점수": f"{r['my_total']} : {r['opp_total']}"}
                  for r in reversed(rows)], hide_index=True)
    last = rows[-1]["feedback"]
    if last:
        st.subheader("가장 최근 피드백")
        for k, v in last.items():
            st.markdown(f"- **{FEEDBACK_LABELS.get(k, k)}**: {v}")


st.set_page_config(page_title="솔로 토론 아레나", page_icon="⚔️")
ui.inject()
if "debate_id" in st.session_state:
    debate(st.session_state["debate_id"])
elif st.session_state.get("view") == "history" and owner():
    history()
else:
    landing()
