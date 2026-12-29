"""Clasifica una publicación: llama al LLM, valida la respuesta y reintenta si hace falta."""

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import ValidationError

from app.classification.llm import (
    MAX_RETRY_WAIT_S,
    LLMClient,
    LLMError,
    LLMUnavailableError,
    Message,
)
from app.classification.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_message
from app.classification.schema import ClassificationOutput
from app.models import Bulletin

logger = logging.getLogger(__name__)
SCHEMA = ClassificationOutput.model_json_schema()


@dataclass(frozen=True)
class ClassificationResult:
    bulletin_id: int
    output: ClassificationOutput | None  # None si no se pudo clasificar
    provider: str
    model: str
    prompt_version: str
    input_chars: int
    input_hash: str
    attempts: int
    latency_ms: int
    needs_review: bool
    error: str | None = None


def _correction(error: str) -> str:
    return (
        "Tu respuesta anterior no es válida:\n"
        f"{error[:1500]}\n"
        "Devuelve solo el objeto JSON corregido, con la forma indicada."
    )


def classify(
    bulletin: Bulletin,
    client: LLMClient,
    *,
    max_input_chars: int,
    review_threshold: float,
    max_attempts: int = 3,
    sleep: Callable[[float], None] = time.sleep,
) -> ClassificationResult:
    """Lanza LLMUnavailableError si el proveedor no atiende: no es un fallo de la publicación."""
    prompt = build_user_message(bulletin, max_input_chars)
    messages = [Message(role="user", content=prompt.text)]
    total_latency = 0
    last_error = "sin intentos"
    model = client.model

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.complete_json(SYSTEM_PROMPT, messages, SCHEMA)
        except LLMError as exc:
            last_error = str(exc)
            if not exc.retryable or attempt == max_attempts:
                if isinstance(exc, LLMUnavailableError):
                    raise
                break
            wait = min(exc.retry_after_s or 2.0 * 2 ** (attempt - 1), MAX_RETRY_WAIT_S)
            logger.warning("llm.retry", extra={"bulletin_id": bulletin.id, "wait_s": wait})
            sleep(wait)
            continue

        total_latency += response.latency_ms
        model = response.model
        try:
            output = ClassificationOutput.model_validate_json(response.text)
        except ValidationError as exc:
            last_error = f"JSON no válido: {exc.errors(include_url=False)}"
        else:
            return ClassificationResult(
                bulletin_id=bulletin.id,
                output=output,
                provider=client.provider,
                model=model,
                prompt_version=PROMPT_VERSION,
                input_chars=prompt.input_chars,
                input_hash=prompt.input_hash,
                attempts=attempt,
                latency_ms=total_latency,
                needs_review=output.confianza < review_threshold,
            )
        # Le devolvemos el error al modelo para que corrija su respuesta.
        messages = [
            *messages,
            Message(role="assistant", content=response.text[:4000] or "(vacío)"),
            Message(role="user", content=_correction(json.dumps(last_error, ensure_ascii=False))),
        ]

    logger.warning(
        "classification.failed", extra={"bulletin_id": bulletin.id, "error": last_error[:500]}
    )
    return ClassificationResult(
        bulletin_id=bulletin.id,
        output=None,
        provider=client.provider,
        model=model,
        prompt_version=PROMPT_VERSION,
        input_chars=prompt.input_chars,
        input_hash=prompt.input_hash,
        attempts=attempt,
        latency_ms=total_latency,
        needs_review=False,
        error=last_error[:2000],
    )
