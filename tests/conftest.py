from datetime import datetime, timezone

import pytest

from solo_debate.store import DebateStore

NOW = datetime(2026, 12, 13, 4, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path):
    return DebateStore(tmp_path / "debates")


@pytest.fixture
def now():
    return NOW
