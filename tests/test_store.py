import pytest

from solo_debate.contracts import SetupRequest
from solo_debate.store import StoreError
from solo_debate.workflows.t01_setup import setup_debate


def test_roundtrip_and_version_conflict(store, now):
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


def test_missing(store):
    assert store.load("dbt_missing") is None
