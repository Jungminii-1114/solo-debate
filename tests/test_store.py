import pytest

from solo_debate.contracts import SetupRequest
from solo_debate.store import StoreError
from solo_debate.workflows.t01_setup import setup_debate


def test_roundtrip_and_version_conflict(any_store, now):
    store = any_store
    debate_id = setup_debate(SetupRequest(topic_id=1, seed=1), store=store, now=now).data.debate_id
    s = store.load(debate_id)
    assert s.created_at == now
    store.save(s.model_copy(update={"version": 1, "cursor": 1}), expected_version=0)
    assert store.load(debate_id).cursor == 1
    with pytest.raises(StoreError) as e:
        store.save(s.model_copy(update={"version": 1}), expected_version=0)
    assert e.value.code == "STALE_STATE"
    with pytest.raises(StoreError):
        store.create(s)


def test_missing(any_store):
    store = any_store
    assert store.load("dbt_missing") is None


def test_list_owned_and_events(any_store, now):
    store = any_store
    mine = [setup_debate(SetupRequest(topic_id=t, seed=1, owner="me@x.com"), store=store, now=now).data.debate_id
            for t in (1, 2)]
    setup_debate(SetupRequest(topic_id=1, seed=1, owner="other@x.com"), store=store, now=now)
    setup_debate(SetupRequest(topic_id=1, seed=1), store=store, now=now)  # anonymous
    assert sorted(s.debate_id for s in store.list_owned("me@x.com")) == sorted(mine)
    assert store.list_owned("nobody@x.com") == []
    store.append_event(mine[0], "note", detail="ok")  # must not raise on either backend


def test_make_store_picks_backend(monkeypatch, tmp_path):
    from solo_debate import store as store_mod

    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert isinstance(store_mod.make_store(), store_mod.DebateStore)
    monkeypatch.setenv("DATABASE_URL", "postgresql://example")
    monkeypatch.setattr(store_mod, "PgDebateStore", lambda url: ("pg", url))
    assert store_mod.make_store() == ("pg", "postgresql://example")
