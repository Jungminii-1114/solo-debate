"""N-15 render_ab_report (docs/small-nodes/N-15.md). Numbers and conditions only; no conclusion sentences."""

from __future__ import annotations

from ..contracts import NodeResult


def fmt_pct(x) -> str:
    return "—" if x is None else f"{x * 100:.0f}%"


def fmt_num(x) -> str:
    return "—" if x is None else f"{x:.1f}"


def render_ab_report(metrics: dict | None, meta: dict) -> NodeResult[str]:
    if metrics is None:
        return NodeResult.fail("render", "NO_METRICS")
    a, b = metrics["A"], metrics["B"]
    sa, sb = a["spread"], b["spread"]
    p95 = b.get("speech_latency_p95_ms")
    lines = [
        "# A/B 적용 전후 비교 결과",
        "",
        f"- 실행: {meta['ran_at']} · 모델: {meta['model']} · 주제: {meta['topic_id']} {meta['motion']}",
        f"- 회차: A {a['runs']}회 · B {b['runs']}회 (실패 회차: A {a['failed_runs'] or '없음'}, B {b['failed_runs'] or '없음'})",
        f"- A = 프롬프트 한 줄 (prompt {meta['prompt_version']}) · "
        f"B = MCP 엔진 + debate-judge Skill (rubric {meta['rubric_version']})",
        f"- 재판정 기준 발언 기록: {meta['base_debate_id'] or '—'} · 시드: {meta['seed']}",
        "",
        "| 지표 | A (적용 전) | B (적용 후) |",
        "| --- | --- | --- |",
        f"| 발언 순서 준수율 | {fmt_pct(a['order_rate'])} | {fmt_pct(b['order_rate'])} |",
        f"| 500자 초과 발언 수 (회당 평균) | {fmt_num(a['over_limit_avg'])} | "
        f"{fmt_num(b['over_limit_avg'])} (엔진이 잡은 초과 {fmt_num(b.get('caught_by_engine_avg'))}) |",
        f"| 판정 형식 완비율 | {fmt_pct(a['format_rate'])} | {fmt_pct(b['format_rate'])} |",
        f"| 재판정 점수 편차 (팀 합계 표준편차, 평균) | {fmt_num(sa['mean'])} (제외 {sa['excluded']}) | "
        f"{fmt_num(sb['mean'])} (제외 {sb['excluded']}) |",
        "",
        "## 보조 지표",
        "",
        "| 항목 | A | B |",
        "| --- | --- | --- |",
        f"| LLM 호출 수 (회당) | {fmt_num(a['calls_avg'])} | {fmt_num(b['calls_avg'])} |",
        f"| 회당 소요 시간 (초) | {fmt_num(a['duration_s_avg'])} | {fmt_num(b['duration_s_avg'])} |",
        f"| AI 발언 생성 p95 | — | {'—' if p95 is None else f'{p95 / 1000:.1f}초'} |",
        f"| 예비 발언 사용 (회당) | — | {fmt_num(b.get('fallback_used_avg'))} |",
        f"| 재판정 승패 일치율 | {fmt_pct(sa['winner_agreement'])} | {fmt_pct(sb['winner_agreement'])} |",
        "",
        "## 조건 차이 (공정성 메모)",
        "",
        "- 두 변형 모두 같은 모델, 같은 주제, 같은 출력 형식 지시를 받았다.",
        "- A에 없는 것: 순서 강제, 발언 길이 자르기, 좌석별 분리 호출, 팀 메모 격리, 근거 카드, 루브릭 기준 문장.",
        "- B는 판정 형식이 틀리면 1회 보정 호출을 한다 (엔진 기능). A는 보정 없이 한 번에 낸다.",
        "- B는 판정 호출을 temperature 0으로 고정한다 (엔진 기능). A는 모델 기본값을 쓴다.",
        f"- 표본은 변형당 {meta['runs']}회라 통계적 결론이 아니라 차이의 방향을 보여준다.",
        "",
    ]
    return NodeResult(status="success", data="\n".join(lines))
