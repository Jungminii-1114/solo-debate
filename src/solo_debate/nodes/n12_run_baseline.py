"""N-12 run_baseline (docs/small-nodes/N-12.md). Variant A: one prompt, no engine, no rubric sentences."""

from __future__ import annotations

import hashlib

from ..config import PACKAGE_DIR
from ..contracts import BaselineRaw, NodeResult, StepDiagnostic
from ..llm import RETRYABLE, LLMError


def output_schema() -> str:
    return (PACKAGE_DIR / "prompts" / "output_schema.json").read_text(encoding="utf-8").strip()


def build_baseline_prompt(topic: dict) -> str:
    template = (PACKAGE_DIR / "prompts" / "baseline_a.md").read_text(encoding="utf-8")
    return template.strip().format(motion=topic["motion"], schema=output_schema())


def run_baseline(topic: dict, llm, *, run_no: int) -> NodeResult[BaselineRaw]:
    prompt = build_baseline_prompt(topic)
    try:
        reply = llm.complete("", prompt)
    except LLMError as e:
        return NodeResult.fail("call_llm", e.code, retryable=e.code in RETRYABLE)
    return NodeResult(status="success", diagnostics={"call_llm": StepDiagnostic(status="success", latency_ms=reply.latency_ms)},
                      data=BaselineRaw(run_no=run_no, text=reply.text, latency_ms=reply.latency_ms,
                                       attempts=reply.attempts,
                                       prompt_version=hashlib.sha256(prompt.encode()).hexdigest()[:12]))
