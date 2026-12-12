"""N-09 load_judge_rubric (docs/small-nodes/N-09.md). Reads skills/debate-judge/SKILL.md, no LLM."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from ..contracts import JudgeRubric, NodeResult, StepDiagnostic

ITEMS = ["logic", "evidence", "rebuttal", "delivery"]
REQUIRED = ["Rubric", "Scoring Rules", "Feedback Format", "Output Schema"]


def split_frontmatter(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        return {}, text
    meta = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
    return {k.strip(): v.strip() for k, v in meta.items()}, m.group(2)


def extract_sections(body: str) -> dict[str, str]:
    parts = re.split(r"^## (.+)$", body, flags=re.M)
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def check_required(sections: dict[str, str]) -> list[str]:
    missing = [s for s in REQUIRED if s not in sections]
    rubric = sections.get("Rubric", "")
    missing += [i for i in ITEMS if not re.search(rf"^### {i}\b", rubric, re.M)]
    return missing


def load_judge_rubric(path: Path) -> NodeResult[JudgeRubric]:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return NodeResult.fail("read_file", "SKILL_NOT_FOUND")
    meta, body = split_frontmatter(text)
    if meta.get("name") != "debate-judge":
        return NodeResult.fail("split_frontmatter", "SKILL_INVALID", reason="frontmatter name")
    sections = extract_sections(body)
    missing = check_required(sections)
    if missing:
        return NodeResult.fail("check_required", "SKILL_INVALID", reason=",".join(missing))

    diags = {"check_required": StepDiagnostic(status="success")}
    if "Examples" not in sections:
        diags["extract_sections"] = StepDiagnostic(status="skipped", reason="NO_EXAMPLES")
    block = "\n\n".join(f"## {s}\n{sections[s]}" for s in REQUIRED + ["Examples"] if s in sections)
    return NodeResult(status="success", diagnostics=diags, data=JudgeRubric(
        name=meta["name"], version=hashlib.sha256(text.encode()).hexdigest()[:12], prompt_block=block, items=ITEMS))
