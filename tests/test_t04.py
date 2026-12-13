import json

from solo_debate.llm import FakeAdapter
from solo_debate.workflows.t04_ab_compare import run_ab
from test_n12_to_n15 import HEADERS, PAYLOAD, baseline_text

SPEECH = "발언입니다.\n---MEMO---\n메모"


def test_ab_runs_two(store, tmp_path):
    missing_one = baseline_text([h for h in HEADERS if h != "찬성 2 반론"])
    replies = ([baseline_text(), missing_one]            # A x2
               + ([SPEECH] * 8 + [json.dumps(PAYLOAD)]) * 2  # B x2
               + [json.dumps(PAYLOAD), "판정 못함"]          # rejudge A x2
               + [json.dumps(PAYLOAD)] * 2)                # rejudge B x2
    llm = FakeAdapter(replies)
    out = tmp_path / "results"
    r = run_ab(llm=llm, store=store, results_dir=out, runs=2, model="fake")
    assert r.status == "success" and llm.replies == []
    lines = (out / "ab_runs.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 8
    m = r.data["metrics"]
    assert m["A"]["order_rate"] == 0.5 and m["B"]["order_rate"] == 1
    assert m["B"]["format_rate"] == 1 and m["B"]["spread"]["mean"] == 0 and m["A"]["spread"]["excluded"] == 1
    report = (out / "ab_result.md").read_text(encoding="utf-8")
    assert "| 발언 순서 준수율 | 50% | 100% |" in report and "조건 차이" in report
    assert (out / "baseline" / "run_1.txt").exists()


def test_only_phase_replaces_failed_run(store, tmp_path):
    out = tmp_path / "results"
    from solo_debate.llm import LLMError
    run_ab(llm=FakeAdapter([LLMError("LLM_RATE_LIMITED"), baseline_text()]), store=store, results_dir=out,
           runs=2, only="A")
    r = run_ab(llm=FakeAdapter([baseline_text(), baseline_text()]), store=store, results_dir=out, runs=2, only="A")
    assert r.error_code == "NO_RUNS"  # B not run yet, but A log now has 2 ok runs
    latest = [json.loads(l) for l in (out / "ab_runs.jsonl").read_text(encoding="utf-8").splitlines()][-2:]
    assert all(x["ok"] for x in latest)
