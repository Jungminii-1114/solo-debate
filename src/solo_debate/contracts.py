"""Shared contracts: NodeResult[T] and the data types passed between nodes.

See docs/small-nodes/common-result-contract.md and docs/naming-conventions.md.
"""

from __future__ import annotations

from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field

from .config import INTERJECT_LIMIT, USER_TURN_SECONDS

T = TypeVar("T")

Team = Literal["PRO", "CON"]
Stage = Literal["opening", "constructive", "rebuttal", "rerebuttal", "closing", "judgment", "interjection"]
Trait = Literal["logic", "case", "value", "attack"]
Mode = Literal["interactive", "auto"]
TeamMemoKind = Literal["strategy", "request", "opponent_summary"]
TEAM_MEMO_LABELS: dict[TeamMemoKind, str] = {
    "strategy": "전략",
    "request": "팀원 요청",
    "opponent_summary": "상대 발언 요약",
}


# --- common return contract -------------------------------------------------

class StepDiagnostic(BaseModel):
    status: Literal["success", "failed", "skipped"]
    error_code: str | None = None
    reason: str | None = None
    retryable: bool | None = None
    count: int | None = None
    latency_ms: int | None = None


class NodeResult(BaseModel, Generic[T]):
    status: Literal["success", "partial", "error"]
    data: T | None = None
    diagnostics: dict[str, StepDiagnostic] = Field(default_factory=dict)
    outcome: str | None = None

    @classmethod
    def fail(cls, step: str, error_code: str, *, reason: str | None = None,
             count: int | None = None, retryable: bool = False,
             diagnostics: dict[str, StepDiagnostic] | None = None) -> "NodeResult[T]":
        diags = dict(diagnostics or {})
        diags[step] = StepDiagnostic(status="failed", error_code=error_code, reason=reason,
                                     retryable=retryable, count=count)
        return cls(status="error", data=None, diagnostics=diags)

    @property
    def error_code(self) -> str | None:
        """First failed step's error code, for callers that only need one code."""
        for d in self.diagnostics.values():
            if d.status == "failed" and d.error_code:
                return d.error_code
        return None


# --- setup (T-01) --------------------------------------------------------------

class SetupRequest(BaseModel):
    # Loose types on purpose: N-01 owns validation and its error codes.
    topic_id: int
    team_size: int = 3
    user_side: str = "PRO"
    user_seat: int | None = 1
    seed: int | None = None
    user_turn_seconds: int = USER_TURN_SECONDS
    interject_limit: int = INTERJECT_LIMIT
    owner: str | None = None  # signed-in player's email; None for anonymous and MCP debates


class ValidatedSetup(BaseModel):
    topic_id: int
    topic_title: str
    motion: str
    team_size: Literal[3, 4]
    user_side: Team
    user_seat: int | None
    user_seat_id: str | None
    mode: Mode
    seed: int | None
    user_turn_seconds: int = USER_TURN_SECONDS
    interject_limit: int = INTERJECT_LIMIT
    owner: str | None = None


class SeatAssignment(BaseModel):
    seat: str
    team: Team | None
    controller: Literal["human", "ai"]
    name: str
    trait: Trait | None
    trait_label: str | None


class Roster(BaseModel):
    seed: int
    seats: list[SeatAssignment]

    def get(self, seat: str) -> SeatAssignment | None:
        return next((s for s in self.seats if s.seat == seat), None)


# --- turns -----------------------------------------------------------------------

class TurnSlot(BaseModel):
    index: int
    seat: str
    stage: Stage


class TranscriptEntry(BaseModel):
    index: int
    seat: str
    stage: Stage
    speaker_seat: str
    controller: Literal["human", "ai", "moderator"]
    text: str
    proxy_by: str | None = None
    timed_out: bool = False
    raw_char_count: int
    final_char_count: int
    violations: list[str] = Field(default_factory=list)
    safety_flags: int = 0
    source: Literal["llm", "fallback", "human", "template"]
    latency_ms: int | None = None
    committed_at: datetime


class TeamMemo(BaseModel):
    index: int
    seat: str
    memo: str
    kind: TeamMemoKind = "strategy"

    @classmethod
    def from_agent(cls, *, index: int, seat: str, text: str) -> TeamMemo | None:
        text = text.strip()
        kind: TeamMemoKind = "strategy"
        for candidate, label in TEAM_MEMO_LABELS.items():
            prefix = f"[{label}]"
            if text.startswith(prefix):
                kind = candidate
                text = text.removeprefix(prefix).strip()
                break
        if text:
            return cls(index=index, seat=seat, memo=text, kind=kind)
        return None


class DebateSession(BaseModel):
    debate_id: str
    version: int = 0
    created_at: datetime
    topic_id: int
    motion: str
    topic_snapshot: dict | None = None
    team_size: Literal[3, 4]
    user_side: Team
    user_seat_id: str | None
    mode: Mode
    roster: Roster
    order: list[TurnSlot]
    cursor: int = 0
    transcript: list[TranscriptEntry] = Field(default_factory=list)
    team_memos: dict[Team, list[TeamMemo]] = Field(default_factory=lambda: {"PRO": [], "CON": []})
    turn_started_at: datetime | None = None
    # Defaults keep snapshots saved before per-debate settings loadable.
    user_turn_seconds: int = USER_TURN_SECONDS
    interject_limit: int = INTERJECT_LIMIT
    owner: str | None = None
    judgment: dict | None = None  # Judgment.model_dump(mode="json"), set by T-03


class NextTurn(BaseModel):
    kind: Literal["agent_turn", "user_turn", "judge_ready", "finished"]
    slot: TurnSlot | None
    is_opening: bool = False
    deadline_at: datetime | None = None
    seconds_left: int | None = None
    remaining_slots: int


class SetupResult(BaseModel):
    debate_id: str
    roster: Roster
    order: list[TurnSlot]
    next_turn: NextTurn


# --- turn cycle (T-02) -------------------------------------------------------------

class TurnContext(BaseModel):
    speaker_seat: str
    slot: TurnSlot
    is_opening: bool = False
    opening_text: str | None = None
    system: str | None = None
    user: str | None = None
    prompt_chars: int = 0


class SpeechDraft(BaseModel):
    seat: str
    stage: Stage
    speaker_seat: str
    speech: str
    team_memo: str = ""
    raw_char_count: int
    source: Literal["llm", "fallback"]
    latency_ms: int | None = None
    attempts: int = 0


class CheckedSpeech(BaseModel):
    seat: str
    stage: Stage
    speaker_seat: str
    text: str
    raw_char_count: int
    final_char_count: int
    violations: list[str] = Field(default_factory=list)
    safety_flags: int = 0
    team_memo: str = ""
    source: Literal["llm", "fallback", "human", "template"]
    latency_ms: int | None = None


class CommitReceipt(BaseModel):
    debate_id: str
    index: int
    seat: str
    new_cursor: int
    new_version: int
    entry: TranscriptEntry


class TurnResult(BaseModel):
    entry: TranscriptEntry
    next_turn: NextTurn
    timed_out: bool = False
    truncated: bool = False
    fallback_used: bool = False


# --- judging (T-03) ----------------------------------------------------------------

class JudgeRubric(BaseModel):
    name: str
    version: str
    prompt_block: str
    items: list[str]


class RawJudgment(BaseModel):
    payload: dict
    raw_text_chars: int
    rubric_version: str
    is_fix_attempt: bool = False
    latency_ms: int | None = None
    attempts: int = 1


class Penalty(BaseModel):
    team: Team
    item: str = "delivery"
    amount: int = 1
    reason: str = "USER_SAFETY_FLAG"


class Judgment(BaseModel):
    team_scores: dict[Team, dict[str, int]]
    totals: dict[Team, int]
    winner: Literal["PRO", "CON", "DRAW"]
    tiebreak: Literal["rebuttal", "draw"] | None = None
    penalties: list[Penalty] = Field(default_factory=list)
    user_feedback: dict[str, str] | None = None
    rationale: dict | None = None
    summary: str
    rubric_version: str
    fixed: bool = False
    schema_errors: list[str] = Field(default_factory=list)
    debate_id: str | None = None
    judged_at: datetime | None = None
    llm_calls: int = 0


# --- A/B compare (T-04) ------------------------------------------------------------

class BaselineRaw(BaseModel):
    run_no: int
    text: str
    latency_ms: int | None = None
    attempts: int = 1
    prompt_version: str


class ParsedSlot(BaseModel):
    seat: str
    stage: Stage
    char_count: int


class ParsedRun(BaseModel):
    """Same shape for A (parsed text) and B (session transcript), so N-14 treats them alike."""
    variant: Literal["A", "B"]
    run_no: int
    slots: list[ParsedSlot] = Field(default_factory=list)
    unknown_headers: list[str] = Field(default_factory=list)
    preamble_chars: int = 0
    judgment_payload: dict | None = None
