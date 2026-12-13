import json
from urllib.parse import urlsplit

import pytest

from solo_debate import topic_generator
from solo_debate.llm import FakeAdapter, LLMError


def test_all_research_cards_reference_public_sources():
    for pack in topic_generator.load_research_topics():
        refs = pack["brief"]["sources"]
        urls = [urlsplit(ref["url"]) for ref in refs]
        assert len({url.geturl() for url in urls}) >= 2
        assert all(url.scheme == "https" and url.hostname for url in urls)
        ids = {ref["id"] for ref in refs}
        for side in ("PRO", "CON"):
            cards = pack["evidence"][side]
            assert len(cards) == 2
            assert all(card["source_id"] in ids for card in cards)


def test_gemini_cannot_add_an_unverified_source(monkeypatch):
    monkeypatch.setattr(topic_generator, "choice", lambda topics: topics[0])
    draft = {
        "motion": "상담원에게 응답 보조 AI를 확대해야 하는가?",
        "questions": ["업무 속도를 어떻게 비교할까?", "상담 품질을 어떻게 점검할까?"],
        "sources": [{"url": "https://example.test/unverified"}],
    }
    with pytest.raises(LLMError, match="TOPIC_FORMAT_INVALID"):
        topic_generator.generate_topic(FakeAdapter([json.dumps(draft)]), recent_topics=[])
