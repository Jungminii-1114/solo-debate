"""N-06 enforce_speech_rules (docs/small-nodes/N-06.md). Pure. Guarantees len(text) <= 500 for AI speech."""

from __future__ import annotations

import re

from ..config import SPEECH_MAX_CHARS
from ..contracts import CheckedSpeech, NodeResult, SpeechDraft, StepDiagnostic

_META = re.compile(r"^\s*(```\w*\s*|\*{0,2}\[[^\]\n]{1,30}\]\*{0,2}\s*|발언\s*[:：]\s*)+")
_SENTENCE_END = re.compile(r"[.!?。…](?=\s|$)")


def strip_meta(text: str) -> str:
    return _META.sub("", text).replace("```", "").strip()


def truncate_at_sentence(text: str, max_chars: int = SPEECH_MAX_CHARS) -> str:
    if len(text) <= max_chars:
        return text
    head = text[:max_chars]
    ends = [m.end() for m in _SENTENCE_END.finditer(head)]
    return head[:ends[-1]].rstrip() if ends else head[:max_chars - 1] + "…"


def mask_terms(text: str, terms: list[str]) -> tuple[str, int]:
    count = 0
    for term in terms:
        count += text.count(term)
        text = text.replace(term, "○○")
    return text, count


def enforce_speech_rules(draft: SpeechDraft, terms: list[str]) -> NodeResult[CheckedSpeech]:
    violations = []
    text = strip_meta(draft.speech)
    if text != draft.speech.strip():
        violations.append("META_STRIPPED")
    if not text:
        return NodeResult.fail("check_empty", "EMPTY_SPEECH")

    text, flags = mask_terms(text, terms)
    if flags:
        violations.append("SAFETY_MASKED")
    cut = truncate_at_sentence(text)
    outcome = None
    if cut != text:
        violations.append("TRUNCATED")
        outcome = "truncated"
    elif flags:
        outcome = "safety_masked"

    return NodeResult(status="success", outcome=outcome,
                      diagnostics={"enforce": StepDiagnostic(status="success", count=len(violations))},
                      data=CheckedSpeech(
                          seat=draft.seat, stage=draft.stage, speaker_seat=draft.speaker_seat, text=cut,
                          raw_char_count=draft.raw_char_count, final_char_count=len(cut), violations=violations,
                          safety_flags=flags, team_memo=draft.team_memo, source=draft.source,
                          latency_ms=draft.latency_ms))
