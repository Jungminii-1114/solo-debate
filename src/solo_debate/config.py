"""H-03: settings. LLM keys are added with H-01 (T-02)."""

from __future__ import annotations

import os
from pathlib import Path

SPEECH_MAX_CHARS = 500
USER_TURN_SECONDS = 120
USER_TURN_GRACE_SECONDS = 5
INTERJECT_MAX_CHARS = 200
INTERJECT_LIMIT = 2  # per debate
# Per-debate ranges the player may choose (N-01 validates).
USER_TURN_SECONDS_RANGE = (30, 600)
INTERJECT_LIMIT_RANGE = (0, 3)
DAILY_DEBATE_LIMIT = 5  # debates per signed-in player per rolling 24 h; each costs ~9 Gemini calls on the owner's key
GENERATED_TOPIC_ID = 0  # resolved from its owning session, outside the preset catalog

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"


def runs_dir() -> Path:
    # Absolute default: Claude Desktop starts the MCP server with an unrelated cwd.
    return Path(os.environ.get("RUNS_DIR", PACKAGE_DIR.parent.parent / "runs"))
SKILL_PATH = PACKAGE_DIR.parent.parent / "skills" / "debate-judge" / "SKILL.md"
