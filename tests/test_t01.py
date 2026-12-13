import json
import re

from solo_debate.contracts import SetupRequest
from solo_debate.store import StoreError, load_topics
from solo_debate.workflows.t01_setup import setup_debate


def test_3v3(store, now):
    r = setup_debate(SetupRequest(topic_id=1), store=store, now=now)
    assert r.status == "success" and re.fullmatch(r"dbt_[0-9a-f]{12}", r.data.debate_id)
    assert len(r.data.roster.seats) == 7 and len(r.data.order) == 10
    assert r.data.next_turn.is_opening
    s = store.load(r.data.debate_id)
    assert s.cursor == 0 and s.version == 0 and s.transcript == [] and s.team_memos == {"PRO": [], "CON": []}
    events = (store.root / f"{r.data.debate_id}.events.jsonl").read_text().splitlines()
    assert json.loads(events[0])["event"] == "debate_created"


def test_4v4_and_auto(store, now):
    r = setup_debate(SetupRequest(topic_id=5, team_size=4, user_seat=None), store=store, now=now)
    assert r.status == "success" and len(r.data.order) == 12
    assert all(s.controller == "ai" for s in r.data.roster.seats)


def test_rejects_unplayable_without_writing(store, now):
    closed = [{**load_topics()[0], "topic_id": 9, "playable": False}]
    r = setup_debate(SetupRequest(topic_id=9), store=store, now=now, topics=closed)
    assert r.status == "error" and r.error_code == "TOPIC_NOT_PLAYABLE"
    assert not store.root.exists() or not any(store.root.iterdir())


def test_store_failure(store, now, monkeypatch):
    def boom(session):
        raise StoreError("STORE_WRITE_FAILED")
    monkeypatch.setattr(store, "create", boom)
    r = setup_debate(SetupRequest(topic_id=1), store=store, now=now)
    assert r.status == "error" and r.error_code == "STORE_WRITE_FAILED"
    assert r.diagnostics["create_session"].retryable is True
