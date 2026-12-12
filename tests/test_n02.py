from solo_debate.contracts import SetupRequest
from solo_debate.nodes.n01_validate_setup import validate_setup
from solo_debate.nodes.n02_assign_roster import assign_roster
from solo_debate.store import load_personas, load_topics

TOPICS, PERSONAS = load_topics(), load_personas()


def roster(**kw):
    return assign_roster(validate_setup(SetupRequest(topic_id=1, **kw), TOPICS).data, PERSONAS)


def test_3v3_seats_and_human():
    r = roster(seed=1)
    seats = r.data.seats
    assert [s.seat for s in seats] == ["MOD", "PRO-1", "PRO-2", "PRO-3", "CON-1", "CON-2", "CON-3"]
    assert [s.seat for s in seats if s.controller == "human"] == ["PRO-1"]
    assert r.data.get("PRO-1").trait is None and r.data.get("MOD").name == "사회자"


def test_seed_reproducible():
    assert roster(seed=7).data == roster(seed=7).data


def test_no_trait_or_name_overlap_across_seeds():
    for seed in range(1000):
        seats = roster(seed=seed).data.seats
        for team in ("PRO", "CON"):
            traits = [s.trait for s in seats if s.team == team and s.controller == "ai"]
            assert len(traits) == len(set(traits))
        names = [s.name for s in seats if s.controller == "ai" and s.seat != "MOD"]
        assert len(names) == len(set(names))


def test_4v4_auto_uses_all_traits():
    seats = roster(team_size=4, user_seat=None, seed=3).data.seats
    for team in ("PRO", "CON"):
        assert sorted(s.trait for s in seats if s.team == team) == ["attack", "case", "logic", "value"]


def test_bad_persona_data():
    setup = validate_setup(SetupRequest(topic_id=1, seed=1), TOPICS).data
    assert assign_roster(setup, {"traits": {"logic": {"label": "x"}}, "names": ["a"] * 9}).error_code == "PERSONA_DATA_INVALID"
    assert assign_roster(setup, {**PERSONAS, "names": ["a", "b"]}).error_code == "PERSONA_DATA_INVALID"


def test_unseeded_records_seed():
    r = roster()
    assert isinstance(r.data.seed, int)
