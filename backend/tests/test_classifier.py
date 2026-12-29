from app.classification.classifier import ClassificationResult, classify
from app.classification.llm import LLMError
from app.classification.taxonomy import Category
from tests.llm_fakes import FakeLLM, make_bulletin, valid_json


def run(llm: FakeLLM) -> tuple[ClassificationResult, list[float]]:
    sleeps: list[float] = []
    result = classify(
        make_bulletin(),
        llm,
        max_input_chars=6000,
        review_threshold=0.9,
        max_attempts=3,
        sleep=sleeps.append,
    )
    return result, sleeps


def test_valid_answer_on_first_try() -> None:
    result, _ = run(FakeLLM(valid_json()))

    assert result.output is not None
    assert result.output.categoria is Category.INFORMACION_PUBLICA
    assert result.attempts == 1
    assert result.needs_review is False


def test_invalid_answer_is_sent_back_for_correction() -> None:
    llm = FakeLLM("esto no es json", valid_json())

    result, _ = run(llm)

    assert result.output is not None
    assert result.attempts == 2
    retry_messages = llm.calls[1]
    assert [m.role for m in retry_messages] == ["user", "assistant", "user"]
    assert retry_messages[1].content == "esto no es json"
    assert "no es válida" in retry_messages[2].content


def test_gives_up_after_max_attempts_and_reports_the_error() -> None:
    result, _ = run(FakeLLM('{"categoria": "x"}', "{}", "[]"))

    assert result.output is None
    assert result.attempts == 3
    assert "JSON no válido" in (result.error or "")


def test_low_confidence_goes_to_review() -> None:
    result, _ = run(FakeLLM(valid_json(confianza=0.62)))

    assert result.needs_review is True


def test_rate_limit_waits_and_retries() -> None:
    llm = FakeLLM(LLMError("429", retryable=True, retry_after_s=5), valid_json())

    result, sleeps = run(llm)

    assert result.output is not None
    assert sleeps == [5]


def test_non_retryable_error_stops_immediately() -> None:
    llm = FakeLLM(LLMError("401 clave", retryable=False))

    result, sleeps = run(llm)

    assert result.output is None
    assert result.attempts == 1
    assert sleeps == []
    assert len(llm.calls) == 1
