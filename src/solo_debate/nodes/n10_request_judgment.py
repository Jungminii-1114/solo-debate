"""N-10 request_judgment (docs/small-nodes/N-10.md). One LLM call (json_mode); no content checks."""

from __future__ import annotations

import json
import re

from ..contracts import JudgeRubric, NodeResult, RawJudgment, StepDiagnostic, TranscriptEntry
from ..llm import RETRYABLE, LLMError
from ..order import STAGE_LABELS


def build_judge_prompt(transcript: list[TranscriptEntry], rubric: JudgeRubric, *, motion: str,
                       user_seat_id: str | None, fix_errors: list[str] | None) -> tuple[str, str]:
    system = ("너는 3:3 팀 토론의 사회자이자 심판이다. 아래 기준(debate-judge Skill)으로만 판정한다.\n"
              f"{rubric.prompt_block}\n출력은 Output Schema의 JSON 하나만. 다른 글을 쓰지 않는다.")
    lines = []
    for e in transcript:
        if e.stage == "opening":  # moderator template is not judged; team memos never enter the transcript
            continue
        tags = (" · 대신 발언" if e.proxy_by else "") + (" · 금칙어 표시" if e.safety_flags else "")
        lines.append(f"{e.index}. [{e.seat} {STAGE_LABELS[e.stage]}{tags}] {e.text}")
    seat = user_seat_id or "없음(자동 모드): user_feedback은 null"
    user = f"논제: {motion}\n[발언 기록]\n" + "\n".join(lines) + f"\n[사용자 좌석] {seat}"
    if fix_errors:
        user += f"\n직전 출력의 오류: {'; '.join(fix_errors)}. 이 오류만 고쳐 같은 스키마로 다시 출력하라."
    return system, user


def parse_json(text: str) -> dict | None:
    stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    for candidate in (stripped, text[text.find("{"):text.rfind("}") + 1]):
        try:
            value = json.loads(candidate)
            if isinstance(value, dict):
                return value
        except ValueError:
            pass
    return None


def request_judgment(transcript: list[TranscriptEntry], rubric: JudgeRubric, *, motion: str,
                     user_seat_id: str | None, llm, fix_errors: list[str] | None = None) -> NodeResult[RawJudgment]:
    if not any(e.stage != "opening" for e in transcript):
        return NodeResult.fail("build_judge_prompt", "EMPTY_TRANSCRIPT")
    system, user = build_judge_prompt(transcript, rubric, motion=motion, user_seat_id=user_seat_id,
                                      fix_errors=fix_errors)
    try:
        reply = llm.complete(system, user, json_mode=True, temperature=0)  # same transcript -> same verdict
    except LLMError as e:
        return NodeResult.fail("call_llm", e.code, retryable=e.code in RETRYABLE)
    diags = {"call_llm": StepDiagnostic(status="success", latency_ms=reply.latency_ms, count=reply.attempts)}

    payload = parse_json(reply.text)
    if payload is None:
        return NodeResult.fail("parse_json", "JUDGMENT_NOT_JSON", diagnostics=diags)
    diags["parse_json"] = StepDiagnostic(status="success")
    return NodeResult(status="success", diagnostics=diags, data=RawJudgment(
        payload=payload, raw_text_chars=len(reply.text), rubric_version=rubric.version,
        is_fix_attempt=bool(fix_errors), latency_ms=reply.latency_ms, attempts=reply.attempts))
