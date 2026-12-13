"""Speaking order: the single source of truth (docs/naming-conventions.md §3)."""

from __future__ import annotations

from .contracts import TurnSlot

_BASE_3V3 = [
    ("MOD", "opening"),
    ("PRO-1", "constructive"),
    ("CON-1", "constructive"),
    ("PRO-2", "rebuttal"),
    ("CON-2", "rebuttal"),
    ("PRO-3", "rerebuttal"),
    ("CON-3", "rerebuttal"),
    ("CON-1", "closing"),
    ("PRO-1", "closing"),
    ("MOD", "judgment"),
]

# 4v4: seat 4 of each team gets one more rebuttal right after CON-2's.
_BASE_4V4 = _BASE_3V3[:5] + [("PRO-4", "rebuttal"), ("CON-4", "rebuttal")] + _BASE_3V3[5:]


def _slots(base: list[tuple[str, str]]) -> list[TurnSlot]:
    return [TurnSlot(index=i, seat=seat, stage=stage) for i, (seat, stage) in enumerate(base)]


ORDER_3V3: list[TurnSlot] = _slots(_BASE_3V3)
ORDER_4V4: list[TurnSlot] = _slots(_BASE_4V4)


def order_for(team_size: int) -> list[TurnSlot]:
    return [s.model_copy() for s in (ORDER_3V3 if team_size == 3 else ORDER_4V4)]


STAGE_LABELS = {
    "opening": "오프닝",
    "constructive": "입론",
    "rebuttal": "반론",
    "rerebuttal": "재반론",
    "closing": "최종 발언",
    "judgment": "판정",
    "interjection": "끼어들기",
}
