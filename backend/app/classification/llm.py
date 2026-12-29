"""Clientes de LLM por HTTP (sin SDKs): Groq (API compatible con OpenAI) y Anthropic.

Ambos devuelven el texto JSON de la respuesta; validarlo es cosa del clasificador.
"""

import json
import time
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

RETRYABLE_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504, 529})
MAX_RETRY_WAIT_S = 60.0  # si el proveedor pide esperar más, no se reintenta en esta pasada


class LLMError(Exception):
    def __init__(self, message: str, *, retryable: bool, retry_after_s: float | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.retry_after_s = retry_after_s


class LLMUnavailableError(LLMError):
    """El proveedor no atiende (cupo, clave, modelo retirado, caída).

    No es culpa de la publicación: fallaría igual con cualquier otra.
    """


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    latency_ms: int
    usage: dict[str, Any] = field(default_factory=dict)


class LLMClient(Protocol):
    provider: str
    model: str

    def complete_json(
        self, system: str, messages: list[Message], schema: dict[str, Any]
    ) -> LLMResponse: ...


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    try:
        return float(value) if value else None
    except ValueError:
        return None


def _raise_for_status(response: httpx.Response, provider: str) -> None:
    if response.status_code < 400:
        return
    try:
        detail = response.json().get("error", {})
        message = detail.get("message") if isinstance(detail, dict) else str(detail)
    except ValueError:
        message = response.text[:300]
    code, lowered = response.status_code, (message or "").lower()
    retry_after_s = _retry_after(response)
    text = f"{provider} respondió {code}: {message}"
    if code in RETRYABLE_STATUS:
        # Un límite por día no se arregla esperando unos segundos.
        exhausted = "per day" in lowered or (retry_after_s or 0) > MAX_RETRY_WAIT_S
        raise LLMUnavailableError(text, retryable=not exhausted, retry_after_s=retry_after_s)
    if code in {401, 403}:
        raise LLMUnavailableError(f"{text} (revisa la clave de API en .env)", retryable=False)
    if code == 404 or "decommissioned" in lowered:
        raise LLMUnavailableError(
            f"{text} (revisa el nombre del modelo en .env; Groq retira modelos a menudo)",
            retryable=False,
        )
    raise LLMError(text, retryable=False)


class GroqClient:
    provider = "groq"
    base_url = "https://api.groq.com/openai/v1"

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        timeout_s: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_s,
            transport=transport,
        )

    def complete_json(
        self, system: str, messages: list[Message], schema: dict[str, Any]
    ) -> LLMResponse:
        # Modo JSON simple: lo admiten todos los modelos de Groq (el de esquema estricto, no).
        # El esquema va en el prompt de sistema y se valida al recibir la respuesta.
        payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
        }
        started = time.monotonic()
        try:
            response = self._client.post("/chat/completions", json=payload)
        except httpx.TransportError as exc:
            raise LLMUnavailableError(f"groq: error de red ({exc!r})", retryable=True) from exc
        _raise_for_status(response, self.provider)
        data = response.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("groq: respuesta sin contenido", retryable=True) from exc
        return LLMResponse(
            text=text or "",
            model=data.get("model", self.model),
            latency_ms=int((time.monotonic() - started) * 1000),
            usage=data.get("usage") or {},
        )

    def list_models(self) -> list[str]:
        response = self._client.get("/models")
        _raise_for_status(response, self.provider)
        return sorted(item["id"] for item in response.json().get("data", []))


class AnthropicClient:
    provider = "anthropic"
    base_url = "https://api.anthropic.com/v1"
    tool_name = "guardar_clasificacion"

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        timeout_s: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
            timeout=timeout_s,
            transport=transport,
        )

    def complete_json(
        self, system: str, messages: list[Message], schema: dict[str, Any]
    ) -> LLMResponse:
        # Salida estructurada con una herramienta obligatoria cuyo input_schema es el esquema.
        payload = {
            "model": self.model,
            "max_tokens": 1024,
            "temperature": 0,
            "system": system,
            "tools": [
                {
                    "name": self.tool_name,
                    "description": "Guarda la clasificación de la publicación.",
                    "input_schema": schema,
                }
            ],
            "tool_choice": {"type": "tool", "name": self.tool_name},
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        started = time.monotonic()
        try:
            response = self._client.post("/messages", json=payload)
        except httpx.TransportError as exc:
            raise LLMUnavailableError(f"anthropic: error de red ({exc!r})", retryable=True) from exc
        _raise_for_status(response, self.provider)
        data = response.json()
        tool_inputs = [
            block.get("input")
            for block in data.get("content", [])
            if block.get("type") == "tool_use" and block.get("name") == self.tool_name
        ]
        if not tool_inputs:
            raise LLMError("anthropic: la respuesta no usa la herramienta", retryable=True)
        return LLMResponse(
            text=json.dumps(tool_inputs[0], ensure_ascii=False),
            model=data.get("model", self.model),
            latency_ms=int((time.monotonic() - started) * 1000),
            usage=data.get("usage") or {},
        )
