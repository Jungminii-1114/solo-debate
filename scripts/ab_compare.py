"""A/B before/after comparison CLI (docs/big-nodes/T-04.md).

    uv run python scripts/ab_compare.py --runs 5 --topic 1 --seed 42 [--only A|B|rejudge]

Needs GEMINI_API_KEY and GEMINI_MODEL in the environment. Re-run one phase with --only to replace failed runs.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from solo_debate.llm import GeminiAdapter, LLMError
from solo_debate.store import DebateStore
from solo_debate.workflows.t04_ab_compare import PHASES, run_ab


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--topic", type=int, default=1)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--only", choices=PHASES)
    p.add_argument("--results", type=Path, default=Path("results"))
    args = p.parse_args()

    try:
        llm = GeminiAdapter.from_env()
    except LLMError as e:
        print(f"설정 오류: {e.code} (GEMINI_API_KEY, GEMINI_MODEL 확인)", file=sys.stderr)
        return 2
    r = run_ab(llm=llm, store=DebateStore(), results_dir=args.results, topic_id=args.topic, runs=args.runs,
               seed=args.seed, only=args.only, model=llm.model)
    if r.status == "error":
        print(f"실패: {r.error_code} {json.dumps({k: v.reason for k, v in r.diagnostics.items()}, ensure_ascii=False)}",
              file=sys.stderr)
        return 1
    print(f"{r.status} {r.outcome or ''} -> {r.data['report_path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
