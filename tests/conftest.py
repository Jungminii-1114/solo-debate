import os
from datetime import datetime, timezone

import pytest

from solo_debate.store import DebateStore, PgDebateStore

NOW = datetime(2026, 12, 13, 4, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path):
    return DebateStore(tmp_path / "debates")


@pytest.fixture(params=["file", "postgres"])
def any_store(request, tmp_path):
    """Both backends must behave the same. Postgres runs only when TEST_DATABASE_URL points at a scratch database."""
    if request.param == "file":
        return DebateStore(tmp_path / "debates")
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    import psycopg

    with psycopg.connect(url, autocommit=True) as c:
        c.execute("drop table if exists debates, debate_events")
    return PgDebateStore(url)


@pytest.fixture
def now():
    return NOW
