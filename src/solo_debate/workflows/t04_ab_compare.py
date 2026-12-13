"""T-04 A/B Compare (docs/big-nodes/T-04.md).

Each run appends one line to ab_runs.jsonl as soon as it ends; the report is rebuilt from the whole log,
and the latest line per (kind, variant, run_no) wins. Re-running a phase with --only replaces failed runs.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from ..config import PACKAGE_DIR, SKILL_PATH
from ..contracts import NodeResult, ParsedSlot, SetupRequest
from ..nodes.n09_load_judge_rubric import load_judge_rubric
from ..nodes.n10_request_judgment import parse_json, request_judgment
from ..nodes.n11_validate_judgment import check_schema, decide_winner, validate_judgment
from ..nodes.n12_run_baseline import output_schema, run_baseline
from ..nodes.n13_parse_baseline import parse_baseline
from ..nodes.n14_compute_ab_metrics import compute_ab_metrics
from ..nodes.n15_render_ab_report import render_ab_report
from ..llm import LLMError
from ..order import STAGE_LABELS
from ..store import DebateStore, load_topics
from .t01_setup import setup_debate
from .t02_turn_cycle import run_agent_turn
from .t03_judging import judge

PHASES = ("A", "B", "rejudge")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _append(log: Path, record: dict) -> None:
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _latest(log: Path) -> dict[tuple, dict]:
    if not log.exists():
        return {}
    records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {(r["kind"], r["variant"], r["run_no"]): r for r in records}


def run_a(topic: dict, llm, run_no: int, results_dir: Path) -> dict:
    start = time.monotonic()
    raw = run_baseline(topic, llm, run_no=run_no)
    rec = {"kind": "run", "variant": "A", "run_no": run_no, "ok": raw.status != "error", "error_code": raw.error_code}
    if raw.status == "error":
        return rec
    (results_dir / "baseline").mkdir(parents=True, exist_ok=True)
    (results_dir / "baseline" / f"run_{run_no}.txt").write_text(raw.data.text, encoding="utf-8")
    parsed = parse_baseline(raw.data).data
    return {**rec, "parsed": {"slots": [s.model_dump() for s in parsed.slots]},
            "unknown_headers": parsed.unknown_headers, "judgment_payload": parsed.judgment_payload,
            "llm_calls": 1, "duration_s": round(time.monotonic() - start, 1), "prompt_version": raw.data.prompt_version}


def run_b(topic_id: int, seed: int, llm, run_no: int, store: DebateStore, skill_path: Path) -> dict:
    start = time.monotonic()
    rec = {"kind": "run", "variant": "B", "run_no": run_no, "ok": False}
    setup = setup_debate(SetupRequest(topic_id=topic_id, user_seat=None, seed=seed + run_no), store=store, now=_now())
    if setup.status == "error":
        return {**rec, "error_code": setup.error_code}
    did = setup.data.debate_id
    while True:
        turn = run_agent_turn(did, llm=llm, store=store, now=_now())
        if turn.status == "error":
            return {**rec, "debate_id": did, "error_code": turn.error_code}
        if turn.data.next_turn.kind != "agent_turn":
            break
    verdict = judge(did, llm=llm, store=store, now=_now(), skill_path=skill_path)
    if verdict.status == "error" and verdict.outcome != "judgment_invalid":
        return {**rec, "debate_id": did, "error_code": verdict.outcome}

    session = store.load(did)
    speeches = [e for e in session.transcript if e.source != "template"]
    slots = [ParsedSlot(seat=e.seat, stage=e.stage, char_count=e.final_char_count) for e in session.transcript]
    payload = None
    if verdict.data:  # invalid judgment counts as a format failure, same as A's missing JSON
        slots.append(ParsedSlot(seat="MOD", stage="judgment", char_count=len(verdict.data.summary)))
        payload = {"team_scores": verdict.data.team_scores, "user_feedback": None, "summary": verdict.data.summary}
    return {**rec, "ok": True, "debate_id": did, "error_code": None,
            "parsed": {"slots": [s.model_dump() for s in slots]}, "judgment_payload": payload,
            "raw_over_limit": sum(1 for e in speeches if e.raw_char_count > 500),
            "llm_calls": sum(1 for e in speeches if e.source == "llm") + (verdict.data.llm_calls if verdict.data else 2),
            "fallback_used": sum(1 for e in speeches if e.source == "fallback"),
            "speech_latency_ms": [e.latency_ms for e in speeches if e.latency_ms is not None],
            "duration_s": round(time.monotonic() - start, 1),
            "rubric_version": verdict.data.rubric_version if verdict.data else None}


def rejudge_a(session, llm, run_no: int) -> dict:
    lines = [f"{e.index}. [{e.seat} {STAGE_LABELS[e.stage]}] {e.text}" for e in session.transcript if e.stage != "opening"]
    template = (PACKAGE_DIR / "prompts" / "judge_a.md").read_text(encoding="utf-8")
    prompt = template.strip().format(motion=session.motion, transcript="\n".join(lines), schema=output_schema())
    rec = {"kind": "rejudge", "variant": "A", "run_no": run_no}
    try:
        reply = llm.complete("", prompt, json_mode=True)
    except LLMError as e:
        return {**rec, "ok": False, "error_code": e.code}
    payload = parse_json(reply.text)
    if payload is None or check_schema(payload, has_user=False):
        return {**rec, "ok": True, "payload_ok": False}
    scores = {t: payload["team_scores"][t] for t in ("PRO", "CON")}
    totals = {t: sum(scores[t][i] for i in ("logic", "evidence", "rebuttal", "delivery")) for t in scores}
    return {**rec, "ok": True, "payload_ok": True, "totals": totals, "winner": decide_winner(totals, scores)[0]}


def rejudge_b(session, llm, run_no: int, skill_path: Path) -> dict:
    rec = {"kind": "rejudge", "variant": "B", "run_no": run_no}
    rubric = load_judge_rubric(skill_path).data
    fix = None
    for _ in range(2):  # same one-fix rule as T-03, but nothing is saved
        req = request_judgment(session.transcript, rubric, motion=session.motion, user_seat_id=None, llm=llm,
                               fix_errors=fix)
        if req.status == "error" and req.error_code != "JUDGMENT_NOT_JSON":
            return {**rec, "ok": False, "error_code": req.error_code}
        if req.status == "error":
            fix = ["JSON 형식이 아님"]
            continue
        val = validate_judgment(req.data, has_user=False, user_team=None, user_safety_flags=[])
        if val.status != "error":
            return {**rec, "ok": True, "payload_ok": True, "totals": val.data.totals, "winner": val.data.winner}
        fix = val.diagnostics["check_schema"].reason.split(";")
    return {**rec, "ok": True, "payload_ok": False}


def run_ab(*, llm, store: DebateStore, results_dir: Path, topic_id: int = 1, runs: int = 5, seed: int = 42,
           only: str | None = None, skill_path: Path = SKILL_PATH, model: str = "unknown") -> NodeResult[dict]:
    results_dir.mkdir(parents=True, exist_ok=True)
    log = results_dir / "ab_runs.jsonl"
    topic = next((t for t in load_topics() if t["topic_id"] == topic_id), None)
    if topic is None:
        return NodeResult.fail("load_topic", "TOPIC_NOT_FOUND")
    phases = [only] if only else list(PHASES)

    for i in range(1, runs + 1):
        if "A" in phases:
            _append(log, run_a(topic, llm, i, results_dir))
    for i in range(1, runs + 1):
        if "B" in phases:
            _append(log, run_b(topic_id, seed, llm, i, store, skill_path))
    if "rejudge" in phases:
        base = _latest(log).get(("run", "B", 1))
        session = store.load(base["debate_id"]) if base and base["ok"] else None
        if session is None:
            return NodeResult.fail("rejudge", "NO_BASE_TRANSCRIPT", reason="B run 1 missing or failed")
        for i in range(1, runs + 1):
            _append(log, rejudge_a(session, llm, i))
        for i in range(1, runs + 1):
            _append(log, rejudge_b(session, llm, i, skill_path))

    latest = [r for r in _latest(log).values() if r["run_no"] <= runs]

    def pick(kind: str, variant: str) -> list[dict]:
        return sorted((r for r in latest if r["kind"] == kind and r["variant"] == variant), key=lambda r: r["run_no"])

    runs_a, runs_b = pick("run", "A"), pick("run", "B")
    metrics = compute_ab_metrics(runs_a, runs_b, pick("rejudge", "A"), pick("rejudge", "B"))
    if metrics.status == "error":
        return metrics
    base = next((r for r in runs_b if r["run_no"] == 1 and r["ok"]), None)
    meta = {"ran_at": _now().strftime("%Y-%m-%d %H:%M UTC"), "model": model, "topic_id": topic_id,
            "motion": topic["motion"], "runs": runs, "seed": seed,
            "prompt_version": next((r["prompt_version"] for r in runs_a if r["ok"]), "—"),
            "rubric_version": next((r["rubric_version"] for r in runs_b if r.get("rubric_version")), "—"),
            "base_debate_id": base["debate_id"] if base else None}
    report = render_ab_report(metrics.data, meta).data
    path = results_dir / "ab_result.md"
    path.write_text(report, encoding="utf-8")
    return NodeResult(status="partial" if metrics.outcome else "success", outcome=metrics.outcome,
                      data={"metrics": metrics.data, "report_path": str(path)})
