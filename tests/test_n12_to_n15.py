import json

from solo_debate.config import SKILL_PATH
from solo_debate.contracts import BaselineRaw, ParsedRun, ParsedSlot
from solo_debate.llm import FakeAdapter
from solo_debate.nodes.n11_validate_judgment import check_schema
from solo_debate.nodes.n12_run_baseline import build_baseline_prompt, run_baseline
from solo_debate.nodes.n13_parse_baseline import parse_baseline
from solo_debate.nodes.n14_compute_ab_metrics import compute_ab_metrics, format_ok, order_ok, over_limit_count, score_spread
from solo_debate.nodes.n15_render_ab_report import render_ab_report
from solo_debate.store import load_topics

HEADERS = ["사회자 오프닝", "찬성 1 입론", "반대 1 입론", "찬성 2 반론", "반대 2 반론", "찬성 3 재반론",
           "반대 3 재반론", "반대 최종 발언", "찬성 최종 발언", "사회자 판정"]
PAYLOAD = {"team_scores": {"PRO": {"logic": 4, "evidence": 3, "rebuttal": 4, "delivery": 4},
                           "CON": {"logic": 3, "evidence": 4, "rebuttal": 3, "delivery": 4}},
           "user_feedback": None, "summary": "총평"}


def baseline_text(headers=HEADERS, body="발언입니다."):
    parts = [f"[{h}]\n{body}" for h in headers[:-1]]
    return "\n\n".join(parts + [f"[{headers[-1]}]\n판정합니다.\n```json\n{json.dumps(PAYLOAD)}\n```"])


def raw(text):
    return BaselineRaw(run_no=1, text=text, prompt_version="v")


def test_baseline_prompt_fairness():
    prompt = build_baseline_prompt(load_topics()[0])
    rubric_sentence = "주장-근거-결론이 끊김 없이 이어지고"
    assert rubric_sentence in SKILL_PATH.read_text(encoding="utf-8") and rubric_sentence not in prompt
    assert '"team_scores"' in prompt and "500자" in prompt
    r = run_baseline(load_topics()[0], FakeAdapter(["원문"]), run_no=3)
    assert r.data.text == "원문" and r.data.run_no == 3


def test_parse_variants():
    r = parse_baseline(raw(baseline_text()))
    assert r.status == "success" and len(r.data.slots) == 10 and r.data.judgment_payload == PAYLOAD
    assert order_ok(r.data) == 1
    r = parse_baseline(raw(baseline_text([h for h in HEADERS if h != "찬성 2 반론"])))
    assert r.outcome == "headers_incomplete" and len(r.data.slots) == 9 and order_ok(r.data) == 0
    text = baseline_text().replace("[찬성 1 입론]", "**[ 찬성1 입론 ]**")
    assert parse_baseline(raw(text)).status == "success"
    r = parse_baseline(raw("그냥 서술한 토론입니다."))
    assert r.outcome == "no_headers" and r.data.slots == [] and order_ok(r.data) == 0


def slot(stage, n):
    return ParsedSlot(seat="PRO-1", stage=stage, char_count=n)


def test_metric_pieces():
    run = ParsedRun(variant="A", run_no=1, slots=[slot("constructive", 501), slot("rebuttal", 501), slot("judgment", 900)])
    assert over_limit_count(run) == 2
    bad = json.loads(json.dumps(PAYLOAD))
    bad["team_scores"]["CON"]["logic"] = 7
    for p in [PAYLOAD, bad, {}, {"team_scores": None}, {**PAYLOAD, "summary": ""}] * 2:
        assert format_ok(p) == int(not check_schema(p, has_user=False))
    assert format_ok(None) == 0
    rec = lambda t, ok=True: {"payload_ok": ok, "totals": {"PRO": t, "CON": t}, "winner": "DRAW"}
    assert score_spread([rec(14)] * 5)["mean"] == 0
    s = score_spread([rec(10), rec(14), rec(18), rec(0, False), rec(0, False)])
    assert s["excluded"] == 2 and round(s["PRO"], 3) == 3.266
    assert score_spread([rec(14), rec(0, False)])["mean"] is None


def test_report_format():
    run = lambda v: {"ok": True, "run_no": 1, "parsed": {"slots": []}, "judgment_payload": None, "llm_calls": 1,
                     "duration_s": 2.0, "raw_over_limit": 1, "fallback_used": 0, "speech_latency_ms": [1000, 2000]}
    m = compute_ab_metrics([run("A")], [run("B")], [], []).data
    md = render_ab_report(m, {"ran_at": "t", "model": "m", "topic_id": 1, "motion": "논제", "runs": 1, "seed": 42,
                              "prompt_version": "p", "rubric_version": "r", "base_debate_id": None}).data
    rows = [l for l in md.splitlines() if l.startswith("| ") and "지표" not in l and "---" not in l]
    assert len([l for l in rows[:4]]) == 4 and "| 발언 순서 준수율 | 0% | 0% |" in md
    assert "— (제외 0)" in md and "조건 차이" in md and "2.0초" in md
    assert compute_ab_metrics([], [run("B")], [], []).error_code == "NO_RUNS"
