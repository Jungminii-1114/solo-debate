"""Draw a sourced brief and draft a motion within its scope."""

import json
from secrets import choice
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from .config import DATA_DIR, GENERATED_TOPIC_ID
from .llm import LLMError

SYSTEM = """제공된 공개 자료의 배경과 찬반 쟁점을 읽고 한국어 토론 면접 연습 문항을 만든다.
지정된 범위에서 찬반을 나눌 수 있는 구체적인 결정 한 가지를 묻는다. 지정 핵심어를 논제에 그대로 넣는다.
JSON의 motion은 논제 하나, questions는 양쪽 관점을 살필 준비 질문 두 개다.
새 사건·수치·법 조항·출처를 보태지 말고, 출처의 결론처럼 정책의 당위를 단정하지 않는다."""

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=120)]


class TopicDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    motion: Question
    questions: list[Question] = Field(min_length=2, max_length=2)


def load_research_topics() -> list[dict]:
    return json.loads((DATA_DIR / "research_topics.json").read_text(encoding="utf-8"))


def _normalize(text: str) -> str:
    return "".join(char for char in text.casefold() if char.isalnum())


def generate_topic(llm, *, recent_topics: list[str]) -> dict:
    catalog = load_research_topics()
    excluded = {_normalize(text) for text in recent_topics}
    eligible = [topic for topic in catalog if _normalize(topic["title"]) not in excluded]
    if not eligible:
        recent_pair = {_normalize(text) for text in recent_topics[-2:]}
        eligible = [topic for topic in catalog if _normalize(topic["title"]) not in recent_pair]
    chosen = choice(eligible or catalog)
    points = "\n".join(
        f"{side}: {card['title']} · {card['body']}"
        for side, cards in chosen["evidence"].items() for card in cards
    )
    prompt = (
        f"범위: {chosen['scope']}\n핵심어: {chosen['anchor']}\n"
        f"배경: {chosen['brief']['background']}\n{points}\n"
        "최근과 같은 문장의 논제는 피한다.\n" + "\n".join(recent_topics)
    )
    reply = llm.complete(SYSTEM, prompt, temperature=0.9, response_json_schema=TopicDraft.model_json_schema())
    try:
        draft = TopicDraft.model_validate_json(reply.text)
    except ValidationError:
        raise LLMError("TOPIC_FORMAT_INVALID") from None

    motion = _normalize(draft.motion)
    if motion in excluded:
        raise LLMError("TOPIC_REPEATED")
    if _normalize(chosen["anchor"]) not in motion:
        raise LLMError("TOPIC_FORMAT_INVALID")

    return {
        "topic_id": GENERATED_TOPIC_ID,
        "title": chosen["title"],
        "motion": draft.motion,
        "playable": True,
        "brief": {**chosen["brief"], "questions": draft.questions},
        "evidence": chosen["evidence"],
    }
