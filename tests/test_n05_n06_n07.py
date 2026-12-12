from datetime import timedelta

from solo_debate.contracts import NextTurn, SpeechDraft, TurnContext, TurnSlot
from solo_debate.llm import FakeAdapter, LLMError
from solo_debate.nodes.n05_generate_speech import generate_speech, hide_memo, parse_reply
from solo_debate.nodes.n06_enforce_speech_rules import enforce_speech_rules, truncate_at_sentence
from solo_debate.nodes.n07_accept_user_speech import accept_user_speech

SLOT = TurnSlot(index=3, seat="PRO-2", stage="rebuttal")
CTX = TurnContext(speaker_seat="PRO-2", slot=SLOT, system="s", user="u")
TOPIC = {"fallback": {"PRO": {"rebuttal": "준비된 반론입니다."}}}


def test_parse_reply_uses_last_delimiter():
    assert parse_reply("본문 ---MEMO--- 가짜\n진짜본문\n---MEMO---\n메모") == ("본문 ---MEMO--- 가짜\n진짜본문", "메모")
    assert parse_reply("메모 없음") == ("메모 없음", None)


def test_hide_memo_never_leaks_memo():
    out = []
    feed, flush = hide_memo(out.append)
    text = "안녕하세요 발언입니다.\n---MEMO---\n비밀 메모"
    for i in range(0, len(text), 3):
        feed(text[i:i + 3])
    flush()
    assert "".join(out) == "안녕하세요 발언입니다.\n"
    out.clear()
    feed, flush = hide_memo(out.append)
    feed("끝에 --"); flush()
    assert "".join(out) == "끝에 --"


def test_generate_success_partial_fallback():
    r = generate_speech(CTX, FakeAdapter(["반론 본문\n---MEMO---\n2번 쟁점 공략"]), TOPIC)
    assert r.status == "success" and r.data.team_memo == "2번 쟁점 공략"
    r = generate_speech(CTX, FakeAdapter(["메모 없는 반론"]), TOPIC)
    assert r.status == "partial" and r.diagnostics["parse_reply"].error_code == "MEMO_DELIMITER_MISSING"
    r = generate_speech(CTX, FakeAdapter([LLMError("LLM_RATE_LIMITED")]), TOPIC)
    assert r.outcome == "fallback_used" and r.data.source == "fallback" and r.data.speech.startswith("(예비 발언)")
    r = generate_speech(CTX, FakeAdapter([LLMError("LLM_RATE_LIMITED")]), {})
    assert r.status == "error" and r.diagnostics["load_fallback"].error_code == "FALLBACK_MISSING"


def test_truncate_at_sentence():
    text = "가" * 300 + ". " + "나" * 300 + "."
    assert truncate_at_sentence(text) == "가" * 300 + "."
    cut = truncate_at_sentence("다" * 700)
    assert len(cut) == 500 and cut.endswith("…")


def draft(speech):
    return SpeechDraft(seat="PRO-2", stage="rebuttal", speaker_seat="PRO-2", speech=speech,
                       raw_char_count=len(speech), source="llm")


def test_enforce_rules():
    r = enforce_speech_rules(draft("**[반론]** 상대는 바보같은 주장을 했다. " + "근거. " * 200), ["바보같은"])
    assert r.data.final_char_count <= 500 and "바보같은" not in r.data.text
    assert set(r.data.violations) == {"META_STRIPPED", "SAFETY_MASKED", "TRUNCATED"} and r.data.safety_flags == 1
    assert enforce_speech_rules(draft("```"), []).error_code == "EMPTY_SPEECH"


def user_turn(now):
    return NextTurn(kind="user_turn", slot=TurnSlot(index=1, seat="PRO-1", stage="constructive"),
                    deadline_at=now + timedelta(seconds=120), seconds_left=120, remaining_slots=9)


def test_accept_user(now):
    nt = user_turn(now)
    r = accept_user_speech(nt, "PRO-1", " 저는 찬성합니다. ", now, ["닥쳐"])
    assert r.outcome == "accepted" and r.data.text == "저는 찬성합니다."
    assert accept_user_speech(nt, "PRO-1", "가" * 501, now, []).error_code == "TOO_LONG"
    assert accept_user_speech(nt, "PRO-2", "x", now, []).error_code == "NOT_YOUR_TURN"
    late = now + timedelta(seconds=126)
    assert accept_user_speech(nt, "PRO-1", "가" * 900, late, []).outcome == "timed_out"
    assert accept_user_speech(nt, "PRO-1", "ok", now + timedelta(seconds=124), []).outcome == "accepted"
    flagged = accept_user_speech(nt, "PRO-1", "닥쳐 그냥", now, ["닥쳐"]).data
    assert flagged.safety_flags == 1 and flagged.text == "닥쳐 그냥"
