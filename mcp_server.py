"""MCP server `debate-arena` (docs/architecture.md 3.1). Surface only: every tool calls a Big Node.

    uv run --env-file .env python mcp_server.py      # stdio, for Claude Desktop
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from mcp.server.mcpserver import MCPServer

from solo_debate.contracts import NodeResult, SetupRequest
from solo_debate.llm import GeminiAdapter, LLMError
from solo_debate.nodes.n03_resolve_next_turn import resolve_next_turn
from solo_debate.store import DebateStore, load_topics
from solo_debate.workflows.t01_setup import setup_debate
from solo_debate.workflows.t02_turn_cycle import run_agent_turn as t02_agent, submit_interjection, submit_user_turn
from solo_debate.workflows.t03_judging import judge

mcp = MCPServer("debate-arena", instructions=(
    "3:3 팀 토론 엔진. create_debate로 판을 만들고, next_turn.kind가 agent_turn이면 run_agent_turn, "
    "user_turn이면 사용자 발언을 submit_speech로 보낸다. judge_ready가 되면 judge_debate를 부른다."))

store = DebateStore()
_llm = None  # tests swap in a FakeAdapter


def llm():
    global _llm
    if _llm is None:
        _llm = GeminiAdapter.from_env()
    return _llm


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _err(code: str, message: str = "") -> dict:
    return {"ok": False, "error_code": code, "message": message}


def _fail(r: NodeResult) -> dict:
    # Reasons are short codes from diagnostics: no keys, no raw text.
    return _err(r.error_code or "ERROR", "; ".join(f"{k}: {v.reason}" for k, v in r.diagnostics.items() if v.reason))


def _call(fn):
    try:
        return fn()
    except LLMError as e:
        return _err(e.code, "GEMINI_API_KEY, GEMINI_MODEL 확인" if e.code == "CONFIG_MISSING" else "")


def _next(nt) -> dict:
    return nt.model_dump(mode="json")


@mcp.tool()
def create_debate(topic_id: int, team_size: int = 3, user_side: str = "PRO", user_seat: int | None = 1,
                  user_turn_seconds: int = 120, interject_limit: int = 2) -> dict:
    """토론 한 판을 만든다. user_seat=None이면 AI끼리만 진행한다.
    user_turn_seconds(30~600초)는 내 발언 제한 시간, interject_limit(0~3)은 한 판 끼어들기 횟수다."""
    r = setup_debate(SetupRequest(topic_id=topic_id, team_size=team_size, user_side=user_side, user_seat=user_seat,
                                  user_turn_seconds=user_turn_seconds, interject_limit=interject_limit),
                     store=store, now=_now())
    if r.status == "error":
        return _fail(r)
    d = r.data
    return {"ok": True, "debate_id": d.debate_id, "roster": d.roster.model_dump(mode="json")["seats"],
            "order": [f"{s.index}. {s.seat} {s.stage}" for s in d.order], "next_turn": _next(d.next_turn)}


@mcp.tool()
def get_state(debate_id: str) -> dict:
    """현재 단계, 다음 차례, 남은 칸, 사용자 마감 시각을 본다 (읽기 전용)."""
    session = store.load(debate_id)
    if session is None:
        return _err("DEBATE_NOT_FOUND")
    r = resolve_next_turn(session, _now())
    if r.status == "error":
        return _fail(r)
    return {"ok": True, "cursor": session.cursor, "next_turn": _next(r.data)}


@mcp.tool()
def run_agent_turn(debate_id: str) -> dict:
    """AI 차례(사회자 포함) 발언 하나를 생성해 기록한다."""
    r = _call(lambda: t02_agent(debate_id, llm=llm(), store=store, now=_now()))
    if isinstance(r, dict):
        return r
    if r.status == "error":
        return _fail(r)
    t = r.data
    return {"ok": True, "seat": t.entry.seat, "stage": t.entry.stage, "text": t.entry.text,
            "truncated": t.truncated, "next_turn": _next(t.next_turn)}


@mcp.tool()
def submit_speech(debate_id: str, seat: str, text: str) -> dict:
    """사용자 발언을 낸다 (500자 이하, 120초 안). 시간이 지났으면 AI 팀원이 대신 발언한다."""
    r = _call(lambda: submit_user_turn(debate_id, seat, text, llm=llm(), store=store, now=_now()))
    if isinstance(r, dict):
        return r
    if r.status == "error":
        return _fail(r)
    t = r.data
    out = {"ok": True, "accepted": not t.timed_out, "timed_out": t.timed_out, "next_turn": _next(t.next_turn)}
    if t.timed_out:
        out["proxy_text"] = t.entry.text
    return out


@mcp.tool()
def interject(debate_id: str, text: str) -> dict:
    """상대 팀 AI 발언 직후, 다음 AI 발언 전에만 끼어든다 (200자 이하, 한 판에 2번). 발언 순서는 바뀌지 않는다."""
    r = submit_interjection(debate_id, text, store=store, now=_now())
    if r.status == "error":
        return _fail(r)
    return {"ok": True, "seat": r.data.seat, "text": r.data.text}


@mcp.tool()
def get_evidence(topic_id: int, side: str) -> dict:
    """주제의 한쪽(PRO/CON) 근거 카드를 본다."""
    topic = next((t for t in load_topics() if t["topic_id"] == topic_id), None)
    if topic is None:
        return _err("TOPIC_NOT_FOUND")
    if side not in ("PRO", "CON"):
        return _err("BAD_SIDE", "PRO 또는 CON")
    return {"ok": True, "cards": topic.get("evidence", {}).get(side, [])}


@mcp.tool()
def judge_debate(debate_id: str) -> dict:
    """debate-judge Skill 루브릭으로 판정한다. 이미 판정된 판은 저장된 결과를 돌려준다."""
    r = _call(lambda: judge(debate_id, llm=llm(), store=store, now=_now()))
    if isinstance(r, dict):
        return r
    if r.status == "error":
        return _fail(r)
    j = r.data
    return {"ok": True, "team_scores": j.team_scores, "totals": j.totals, "winner": j.winner,
            "tiebreak": j.tiebreak, "user_feedback": j.user_feedback, "summary": j.summary}


@mcp.resource("debate://topics", mime_type="application/json")
def topics() -> str:
    """주제 목록, 플레이 가능 여부, 근거 카드."""
    return json.dumps(load_topics(), ensure_ascii=False)


@mcp.resource("debate://{debate_id}/transcript", mime_type="application/json")
def transcript(debate_id: str) -> str:
    """공개 발언 기록 (팀 메모 제외)."""
    session = store.load(debate_id)
    if session is None:
        return json.dumps(_err("DEBATE_NOT_FOUND"))
    return json.dumps([e.model_dump(mode="json") for e in session.transcript], ensure_ascii=False)


if __name__ == "__main__":
    mcp.run()
