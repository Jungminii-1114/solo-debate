"""N-14 compute_ab_metrics (docs/small-nodes/N-14.md). Pure. Same yardstick for A and B."""

from __future__ import annotations

import math
from collections import Counter
from statistics import mean, pstdev

from ..config import SPEECH_MAX_CHARS
from ..contracts import NodeResult, ParsedRun, StepDiagnostic
from ..order import ORDER_3V3
from .n11_validate_judgment import check_schema

EXPECTED = [(s.seat, s.stage) for s in ORDER_3V3]


def order_ok(run: ParsedRun) -> int:
    return int([(s.seat, s.stage) for s in run.slots] == EXPECTED)


def over_limit_count(run: ParsedRun) -> int:
    return sum(1 for s in run.slots if s.stage not in ("opening", "judgment") and s.char_count > SPEECH_MAX_CHARS)


def format_ok(payload: dict | None) -> int:
    return int(payload is not None and not check_schema(payload, has_user=False))


def score_spread(rejudges: list[dict]) -> dict:
    """rejudges: records with payload_ok, totals, winner. Format failures are excluded, not scored."""
    good = [r for r in rejudges if r.get("payload_ok")]
    spread = {"excluded": len(rejudges) - len(good), "PRO": None, "CON": None, "mean": None, "winner_agreement": None}
    if len(good) >= 2:
        spread["PRO"] = pstdev(r["totals"]["PRO"] for r in good)
        spread["CON"] = pstdev(r["totals"]["CON"] for r in good)
        spread["mean"] = (spread["PRO"] + spread["CON"]) / 2
    if good:
        spread["winner_agreement"] = Counter(r["winner"] for r in good).most_common(1)[0][1] / len(good)
    return spread


def p95(values: list[int]) -> int | None:
    return sorted(values)[math.ceil(0.95 * len(values)) - 1] if values else None


def _variant(records: list[dict], rejudges: list[dict], variant: str) -> dict:
    ok = [r for r in records if r["ok"]]
    runs = [ParsedRun(variant=variant, run_no=r["run_no"], slots=r["parsed"]["slots"],
                      judgment_payload=r.get("judgment_payload")) for r in ok]
    m = {
        "runs": len(runs),
        "order_rate": mean(order_ok(r) for r in runs) if runs else None,
        "over_limit_avg": mean(over_limit_count(r) for r in runs) if runs else None,
        "format_rate": mean(format_ok(r.judgment_payload) for r in runs) if runs else None,
        "spread": score_spread([r for r in rejudges if r["ok"]]),
        "calls_avg": mean(r["llm_calls"] for r in ok) if ok else None,
        "duration_s_avg": mean(r["duration_s"] for r in ok) if ok else None,
        "failed_runs": sorted(r["run_no"] for r in records if not r["ok"]),
    }
    if variant == "B":
        m["caught_by_engine_avg"] = mean(r["raw_over_limit"] for r in ok) if ok else None
        m["fallback_used_avg"] = mean(r["fallback_used"] for r in ok) if ok else None
        m["speech_latency_p95_ms"] = p95([v for r in ok for v in r["speech_latency_ms"]])
    return m


def compute_ab_metrics(runs_a: list[dict], runs_b: list[dict], rejudge_a: list[dict],
                       rejudge_b: list[dict]) -> NodeResult[dict]:
    metrics = {"A": _variant(runs_a, rejudge_a, "A"), "B": _variant(runs_b, rejudge_b, "B")}
    if not metrics["A"]["runs"] or not metrics["B"]["runs"]:
        return NodeResult.fail("compute", "NO_RUNS", reason=f"A={metrics['A']['runs']} B={metrics['B']['runs']}")
    incomplete = metrics["A"]["failed_runs"] or metrics["B"]["failed_runs"]
    return NodeResult(status="success", outcome="runs_incomplete" if incomplete else None,
                      diagnostics={"compute": StepDiagnostic(status="success")}, data=metrics)
