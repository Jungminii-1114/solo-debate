import pytest

from solo_debate.llm import LLMError, with_retry


def test_retry_then_success():
    calls = iter([LLMError("LLM_RATE_LIMITED"), LLMError("LLM_SERVER_ERROR"), "ok"])
    slept = []

    def call():
        item = next(calls)
        if isinstance(item, LLMError):
            raise item
        return item
    r = with_retry(call, sleep=slept.append)
    assert r.text == "ok" and r.attempts == 3 and slept == [2, 4]


def test_non_retryable_and_exhausted():
    with pytest.raises(LLMError) as e:
        with_retry(lambda: (_ for _ in ()).throw(LLMError("LLM_BAD_REQUEST")), sleep=lambda s: None)
    assert e.value.code == "LLM_BAD_REQUEST"
    with pytest.raises(LLMError) as e:
        with_retry(lambda: "  ", sleep=lambda s: None)
    assert e.value.code == "LLM_EMPTY"


def test_no_retry_after_stream_started():
    n = []

    def call():
        n.append(1)
        raise LLMError("LLM_SERVER_ERROR")
    with pytest.raises(LLMError):
        with_retry(call, sleep=lambda s: None, can_retry=lambda: False)
    assert len(n) == 1
