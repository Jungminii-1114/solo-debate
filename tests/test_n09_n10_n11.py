import json

from solo_debate.config import SKILL_PATH
from solo_debate.contracts import RawJudgment
from solo_debate.llm import FakeAdapter
from solo_debate.nodes.n09_load_judge_rubric import load_judge_rubric
from solo_debate.nodes.n10_request_judgment import request_judgment
from solo_debate.nodes.n11_validate_judgment import validate_judgment

RUBRIC = load_judge_rubric(SKILL_PATH).data
SCORES = {"PRO": {"logic": 4, "evidence": 3, "rebuttal": 4, "delivery": 4},
          "CON": {"logic": 3, "evidence": 4, "rebuttal": 3, "delivery": 4}}
FB = {"strength": "반박이 좋았다.", "improvement": "근거를 더.", "try_sentence": "상대 주장의 전제가 틀렸습니다."}


def payload(**over):
    return {"team_scores": json.loads(json.dumps(SCORES)), "user_feedback": dict(FB), "summary": "총평", **over}


def raw(p):
    return RawJudgment(payload=p, raw_text_chars=1, rubric_version="v")


def validate(p, has_user=True, flags=()):
    return validate_judgment(raw(p), has_user=has_user, user_team="PRO" if has_user else None,
                             user_safety_flags=list(flags))


def test_rubric_loads_and_versions(tmp_path):
    assert RUBRIC.items == ["logic", "evidence", "rebuttal", "delivery"] and "### delivery" in RUBRIC.prompt_block
    text = SKILL_PATH.read_text(encoding="utf-8")
    p = tmp_path / "SKILL.md"
    p.write_text(text.replace("### delivery", "### deliv"), encoding="utf-8")
    assert load_judge_rubric(p).error_code == "SKILL_INVALID"
    p.write_text(text + "x", encoding="utf-8")
    assert load_judge_rubric(p).data.version != RUBRIC.version
    assert load_judge_rubric(tmp_path / "none.md").error_code == "SKILL_NOT_FOUND"


def entries(store, now):
    from solo_debate.contracts import TranscriptEntry
    return [TranscriptEntry(index=i, seat=s, stage=st, speaker_seat=s, controller="ai", text=f"발언{i}",
                            raw_char_count=3, final_char_count=3, source="llm", committed_at=now)
            for i, (s, st) in enumerate([("MOD", "opening"), ("PRO-1", "constructive")])]


def test_request_parsing_and_prompt(store, now):
    tr = entries(store, now)
    for reply in [json.dumps(payload()), "```json\n" + json.dumps(payload()) + "\n```",
                  "판정입니다: " + json.dumps(payload()) + " 끝"]:
        assert request_judgment(tr, RUBRIC, motion="m", user_seat_id="PRO-1", llm=FakeAdapter([reply])).status == "success"
    assert request_judgment(tr, RUBRIC, motion="m", user_seat_id=None, llm=FakeAdapter(["no"])).error_code == "JUDGMENT_NOT_JSON"
    llm = FakeAdapter([json.dumps(payload())])
    r = request_judgment(tr, RUBRIC, motion="m", user_seat_id=None, llm=llm, fix_errors=["CON.delivery out of range"])
    assert r.data.is_fix_attempt and "CON.delivery out of range" in llm.calls[0]["user"]
    assert "발언0" not in llm.calls[0]["user"] and llm.calls[0]["json_mode"] and llm.calls[0]["temperature"] == 0
    assert request_judgment(tr[:1], RUBRIC, motion="m", user_seat_id=None, llm=llm).error_code == "EMPTY_TRANSCRIPT"


def test_totals_winner_tiebreak():
    r = validate(payload(total=99))
    assert r.status == "success" and r.data.totals == {"PRO": 15, "CON": 14} and r.data.winner == "PRO"
    p = payload()
    p["team_scores"]["CON"] = {"logic": 4, "evidence": 4, "rebuttal": 3, "delivery": 4}
    assert (validate(p).data.winner, validate(p).data.tiebreak) == ("PRO", "rebuttal")
    p["team_scores"]["CON"] = dict(SCORES["PRO"])
    assert validate(p).data.winner == "DRAW"


def test_invalid_values():
    for bad in (6, 4.0, True):
        p = payload()
        p["team_scores"]["CON"]["delivery"] = bad
        r = validate(p)
        assert r.status == "error" and "CON.delivery out of range" in r.diagnostics["check_schema"].reason


def test_penalty_and_feedback():
    p = payload()
    p["team_scores"]["PRO"]["delivery"] = 1
    r = validate(p, flags=[0, 2])
    assert r.data.team_scores["PRO"]["delivery"] == 1 and r.data.penalties[0].team == "PRO"
    assert validate(payload(), flags=[1]).data.team_scores["PRO"]["delivery"] == 3
    assert validate(payload(user_feedback=None), has_user=False).status == "success"
    p = payload()
    p["user_feedback"]["try_sentence"] = ""
    r = validate(p)
    assert r.status == "partial" and r.outcome == "feedback_missing" and r.data.user_feedback is None
