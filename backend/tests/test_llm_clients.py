import json

import httpx
import pytest

from app.classification.llm import (
    AnthropicClient,
    GroqClient,
    LLMError,
    LLMUnavailableError,
    Message,
)
from tests.llm_fakes import valid_json

SCHEMA = {"type": "object"}


def groq(handler: httpx.MockTransport) -> GroqClient:
    return GroqClient("gsk-test", "modelo-x", transport=handler)


def test_groq_sends_json_mode_and_returns_content() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "modelo-x",
                "choices": [{"message": {"content": valid_json()}}],
                "usage": {"total_tokens": 900},
            },
        )

    response = groq(httpx.MockTransport(handler)).complete_json(
        "sistema", [Message("user", "hola")], SCHEMA
    )

    body = seen["body"]
    assert isinstance(body, dict)
    assert seen["auth"] == "Bearer gsk-test"
    assert body["response_format"] == {"type": "json_object"}
    assert body["temperature"] == 0
    assert body["messages"][0] == {"role": "system", "content": "sistema"}
    assert json.loads(response.text)["categoria"] == "informacion_publica"
    assert response.usage == {"total_tokens": 900}


def test_groq_rate_limit_is_retryable_with_retry_after() -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(
            429, headers={"retry-after": "7"}, json={"error": {"message": "Rate limit"}}
        )
    )

    with pytest.raises(LLMError) as error:
        groq(transport).complete_json("s", [Message("user", "x")], SCHEMA)

    assert error.value.retryable
    assert error.value.retry_after_s == 7


def test_groq_decommissioned_model_gives_a_clear_hint() -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(
            400, json={"error": {"message": "The model `viejo` has been decommissioned"}}
        )
    )

    with pytest.raises(LLMError, match="nombre del modelo") as error:
        groq(transport).complete_json("s", [Message("user", "x")], SCHEMA)
    assert not error.value.retryable


def test_groq_bad_key_is_not_retried() -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(401, json={"error": {"message": "Invalid API Key"}})
    )

    with pytest.raises(LLMError, match="clave de API") as error:
        groq(transport).complete_json("s", [Message("user", "x")], SCHEMA)
    assert not error.value.retryable


def test_groq_lists_models() -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(200, json={"data": [{"id": "b-model"}, {"id": "a-model"}]})
    )

    assert groq(transport).list_models() == ["a-model", "b-model"]


def test_anthropic_forces_the_tool_and_returns_its_input() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "claude-x",
                "content": [
                    {
                        "type": "tool_use",
                        "name": "guardar_clasificacion",
                        "input": json.loads(valid_json()),
                    }
                ],
            },
        )

    client = AnthropicClient("sk-ant-test", "claude-x", transport=httpx.MockTransport(handler))
    response = client.complete_json("sistema", [Message("user", "hola")], SCHEMA)

    body = seen["body"]
    assert isinstance(body, dict)
    assert body["tool_choice"] == {"type": "tool", "name": "guardar_clasificacion"}
    assert body["tools"][0]["input_schema"] == SCHEMA
    assert body["system"] == "sistema"
    assert json.loads(response.text)["tecnologia"] == "almacenamiento"


@pytest.mark.parametrize(
    ("message", "headers"),
    [
        ("Rate limit reached for model `x` on tokens per day (TPD): Limit 200000", {}),
        ("Rate limit reached", {"retry-after": "536"}),
    ],
)
def test_daily_quota_is_not_a_momentary_limit(message: str, headers: dict[str, str]) -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(429, headers=headers, json={"error": {"message": message}})
    )

    with pytest.raises(LLMUnavailableError) as error:
        groq(transport).complete_json("s", [Message("user", "x")], SCHEMA)
    assert not error.value.retryable


@pytest.mark.parametrize(
    ("status", "message", "retryable"),
    [(401, "Invalid API Key", False), (404, "model not found", False), (503, "overloaded", True)],
)
def test_provider_problems_are_not_the_fault_of_the_publication(
    status: int, message: str, retryable: bool
) -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(status, json={"error": {"message": message}})
    )

    with pytest.raises(LLMUnavailableError) as error:
        groq(transport).complete_json("s", [Message("user", "x")], SCHEMA)
    assert error.value.retryable is retryable


def test_a_rejected_publication_does_not_stop_the_rest() -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(400, json={"error": {"message": "Reduce the model input"}})
    )

    with pytest.raises(LLMError) as error:
        groq(transport).complete_json("s", [Message("user", "x")], SCHEMA)
    assert not isinstance(error.value, LLMUnavailableError)
