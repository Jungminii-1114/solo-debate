from solo_debate.contracts import SetupRequest
from solo_debate.nodes.n01_validate_setup import validate_setup
from solo_debate.store import load_topics

TOPICS = load_topics()


def test_defaults_interactive():
    r = validate_setup(SetupRequest(topic_id=1), TOPICS)
    assert r.status == "success"
    assert r.data.user_seat_id == "PRO-1" and r.data.mode == "interactive" and r.data.team_size == 3


def test_auto_mode():
    r = validate_setup(SetupRequest(topic_id=1, user_seat=None), TOPICS)
    assert r.data.mode == "auto" and r.data.user_seat_id is None


def test_not_playable_and_missing_topic():
    closed = [{**TOPICS[0], "topic_id": 9, "playable": False}]
    assert validate_setup(SetupRequest(topic_id=9), closed).error_code == "TOPIC_NOT_PLAYABLE"
    assert validate_setup(SetupRequest(topic_id=99), TOPICS).error_code == "TOPIC_NOT_FOUND"


def test_seat_range():
    assert validate_setup(SetupRequest(topic_id=5, team_size=4, user_seat=4), TOPICS).status == "success"
    assert validate_setup(SetupRequest(topic_id=5, team_size=3, user_seat=4), TOPICS).error_code == "INVALID_SEAT"
    assert validate_setup(SetupRequest(topic_id=5, user_seat=0), TOPICS).error_code == "INVALID_SEAT"


def test_side_and_size():
    r = validate_setup(SetupRequest(topic_id=1, user_side="pro"), TOPICS)
    assert r.status == "error" and r.data is None and r.error_code == "INVALID_SIDE"
    r = validate_setup(SetupRequest(topic_id=1, team_size=5, user_side="X"), TOPICS)
    assert r.error_code == "INVALID_TEAM_SIZE" and r.diagnostics["check_team"].count == 2


def test_rule_ranges():
    ok = validate_setup(SetupRequest(topic_id=1, user_turn_seconds=300, interject_limit=0), TOPICS)
    assert ok.status == "success" and ok.data.user_turn_seconds == 300 and ok.data.interject_limit == 0
    assert validate_setup(SetupRequest(topic_id=1, user_turn_seconds=10), TOPICS).error_code == "INVALID_TURN_SECONDS"
    assert validate_setup(SetupRequest(topic_id=1, interject_limit=4), TOPICS).error_code == "INVALID_INTERJECT_LIMIT"


def test_all_preset_topics_playable_with_cards():
    for t in TOPICS:
        assert validate_setup(SetupRequest(topic_id=t["topic_id"]), TOPICS).status == "success"
        assert t["evidence"]["PRO"] and t["evidence"]["CON"]
        for side in ("PRO", "CON"):  # a failed AI call can always fall back to a prepared speech
            for stage in ("constructive", "rebuttal", "rerebuttal", "closing"):
                assert 0 < len(t["fallback"][side][stage]) <= 500
