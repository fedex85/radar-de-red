"""Clasifica las publicaciones pendientes. Lo usan la CLI y el worker."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.classification.classifier import ClassificationResult, classify
from app.classification.llm import AnthropicClient, GroqClient, LLMClient, QuotaExceededError
from app.classification.prompt import PROMPT_VERSION
from app.classification.repository import pending_bulletins, save_result
from app.config import Settings
from app.models import Bulletin

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """Falta configuración del LLM en el entorno."""


@dataclass(frozen=True)
class ClassificationSummary:
    pending: int
    ok: int
    to_review: int
    failed: int
    # El LLM no admite más peticiones por ahora: el resto queda para la próxima pasada.
    quota_exceeded: bool = False

    @property
    def remaining(self) -> int:
        return self.pending - self.ok - self.failed


def build_client(settings: Settings) -> LLMClient:
    if settings.llm_provider == "anthropic":
        if settings.anthropic_api_key is None or not settings.anthropic_api_key.get_secret_value():
            raise ConfigError("Falta ANTHROPIC_API_KEY en .env")
        return AnthropicClient(
            settings.anthropic_api_key.get_secret_value(),
            settings.anthropic_model,
            timeout_s=settings.llm_timeout_s,
        )
    if settings.groq_api_key is None or not settings.groq_api_key.get_secret_value():
        raise ConfigError("Falta GROQ_API_KEY en .env (se crea en https://console.groq.com/keys)")
    if not settings.groq_model:
        raise ConfigError(
            "Falta GROQ_MODEL en .env. Consulta los disponibles con: "
            "python -m app.classification --list-models"
        )
    return GroqClient(
        settings.groq_api_key.get_secret_value(),
        settings.groq_model,
        timeout_s=settings.llm_timeout_s,
    )


def classify_pending(
    session_factory: sessionmaker[Session],
    llm: LLMClient,
    settings: Settings,
    *,
    limit: int,
    on_result: Callable[[Bulletin, ClassificationResult], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> ClassificationSummary:
    with session_factory() as session:
        bulletins = pending_bulletins(
            session, prompt_version=PROMPT_VERSION, model=llm.model, limit=limit
        )
    ok = to_review = failed = 0
    quota_exceeded = False
    for index, bulletin in enumerate(bulletins):
        if index:
            sleep(settings.llm_min_interval_s)
        try:
            result = classify(
                bulletin,
                llm,
                max_input_chars=settings.classification_max_input_chars,
                review_threshold=settings.review_threshold,
                max_attempts=settings.llm_max_attempts,
                sleep=sleep,
            )
        except QuotaExceededError as exc:
            logger.warning(
                "classification.quota_exceeded",
                extra={"error": str(exc)[:500], "retry_after_s": exc.retry_after_s},
            )
            quota_exceeded = True
            break
        with session_factory() as session:  # una transacción por publicación: nada se pierde
            save_result(session, result)
            session.commit()
        if result.output is None:
            failed += 1
        else:
            ok += 1
            to_review += result.needs_review
        if on_result:
            on_result(bulletin, result)
    return ClassificationSummary(len(bulletins), ok, to_review, failed, quota_exceeded)
