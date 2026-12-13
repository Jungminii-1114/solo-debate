"""N-13 parse_baseline (docs/small-nodes/N-13.md). Turns A's free text into the shared ParsedRun shape."""

from __future__ import annotations

import re

from ..contracts import BaselineRaw, NodeResult, ParsedRun, ParsedSlot, StepDiagnostic
from .n10_request_judgment import parse_json

HEADER = re.compile(r"^[ \t*]*\[([^\]\n]{2,20})\][ \t*]*", re.M)
HEADER_MAP = {
    "사회자오프닝": ("MOD", "opening"),
    "찬성1입론": ("PRO-1", "constructive"), "반대1입론": ("CON-1", "constructive"),
    "찬성2반론": ("PRO-2", "rebuttal"), "반대2반론": ("CON-2", "rebuttal"),
    "찬성3재반론": ("PRO-3", "rerebuttal"), "반대3재반론": ("CON-3", "rerebuttal"),
    "찬성최종발언": ("PRO-1", "closing"), "반대최종발언": ("CON-1", "closing"),
    "찬성1최종발언": ("PRO-1", "closing"), "반대1최종발언": ("CON-1", "closing"),
    "사회자판정": ("MOD", "judgment"),
}


def split_by_headers(text: str) -> tuple[int, list[tuple[str, str]]]:
    matches = list(HEADER.finditer(text))
    if not matches:
        return len(text.strip()), []
    bodies = [text[m.end():(matches[i + 1].start() if i + 1 < len(matches) else len(text))]
              for i, m in enumerate(matches)]
    return len(text[:matches[0].start()].strip()), [(m.group(1), b.strip()) for m, b in zip(matches, bodies)]


def map_header(header: str) -> tuple[str, str] | None:
    return HEADER_MAP.get(re.sub(r"[\s*]", "", header))


def parse_baseline(raw: BaselineRaw) -> NodeResult[ParsedRun]:
    preamble, parts = split_by_headers(raw.text)
    run = ParsedRun(variant="A", run_no=raw.run_no, preamble_chars=preamble)
    for header, body in parts:
        mapped = map_header(header)
        if mapped is None:
            run.unknown_headers.append(header)
            continue
        seat, stage = mapped
        if stage == "judgment":
            run.judgment_payload = parse_json(body)
            start = body.find("{")
            body = body[:start].strip() if start >= 0 else body  # judgment prose only, JSON excluded
        run.slots.append(ParsedSlot(seat=seat, stage=stage, char_count=len(body)))

    ok = {"split_by_headers": StepDiagnostic(status="success", count=len(run.slots))}
    if not parts:
        return NodeResult(status="success", outcome="no_headers", diagnostics=ok, data=run)
    if len(run.slots) != 10 or run.unknown_headers:
        return NodeResult(status="partial", outcome="headers_incomplete", diagnostics=ok, data=run)
    return NodeResult(status="success", diagnostics=ok, data=run)
