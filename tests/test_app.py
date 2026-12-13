import json

from streamlit.testing.v1 import AppTest

from solo_debate.llm import FakeAdapter
from solo_debate.nodes.n11_validate_judgment import FEEDBACK
from test_n12_to_n15 import PAYLOAD

SPEECH = "발언입니다.\n---MEMO---\n팀 비밀"


def test_play_one_debate_as_pro1(store):
    judged = {**PAYLOAD, "user_feedback": {k: "좋았다" for k in FEEDBACK}}
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.session_state["store"] = store
    at.session_state["llm"] = FakeAdapter([SPEECH] * 6 + [json.dumps(judged)])
    at.run()
    at.button[0].click().run()  # 토론 시작 (topic 1, PRO, seat 1)
    for stage in ("입론", "최종 발언"):  # PRO-1 speaks twice; AI turns run between
        assert stage in at.info[0].value
        at.text_area[0].input("현금 없는 사회는 편리합니다.")
        at.button[0].click().run()
    assert not at.exception and not at.error
    assert at.header[0].value.startswith("판정")
    text = " ".join(m.value for m in at.markdown)
    assert "팀 비밀" not in text and "나에게 주는 피드백" in " ".join(s.value for s in at.subheader)
    assert at.session_state["llm"].replies == []
