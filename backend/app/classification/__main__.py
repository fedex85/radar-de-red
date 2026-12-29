"""Clasifica con IA las publicaciones pendientes.

python -m app.classification                 # hasta 20 pendientes
python -m app.classification --limit 100
python -m app.classification --list-models   # modelos disponibles ahora en Groq
"""

import argparse
import sys
import time

from sqlalchemy.orm import sessionmaker

from app.classification.classifier import classify
from app.classification.llm import AnthropicClient, GroqClient, LLMClient, LLMError
from app.classification.prompt import PROMPT_VERSION
from app.classification.repository import pending_bulletins, save_result
from app.config import Settings, get_settings
from app.db import get_engine
from app.logging_config import configure_logging


class ConfigError(Exception):
    pass


def build_client(settings: Settings) -> LLMClient:
    if settings.llm_provider == "anthropic":
        if settings.anthropic_api_key is None:
            raise ConfigError("Falta ANTHROPIC_API_KEY en .env")
        return AnthropicClient(
            settings.anthropic_api_key.get_secret_value(),
            settings.anthropic_model,
            timeout_s=settings.llm_timeout_s,
        )
    if settings.groq_api_key is None:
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.classification")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--list-models", action="store_true")
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging("WARNING" if args.list_models else settings.log_level)

    if args.list_models:
        if settings.groq_api_key is None:
            print("Falta GROQ_API_KEY en .env", file=sys.stderr)
            return 2
        client = GroqClient(settings.groq_api_key.get_secret_value(), model="")
        try:
            print("\n".join(client.list_models()))
        except LLMError as exc:
            print(exc, file=sys.stderr)
            return 1
        return 0

    try:
        llm = build_client(settings)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2

    session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    with session_factory() as session:
        bulletins = pending_bulletins(
            session, prompt_version=PROMPT_VERSION, model=llm.model, limit=args.limit
        )
    print(f"{len(bulletins)} pendientes · {llm.provider}/{llm.model} · prompt {PROMPT_VERSION}")

    counts = {"ok": 0, "revisar": 0, "fallidas": 0}
    for index, bulletin in enumerate(bulletins):
        if index:
            time.sleep(settings.llm_min_interval_s)
        result = classify(
            bulletin,
            llm,
            max_input_chars=settings.classification_max_input_chars,
            review_threshold=settings.review_threshold,
            max_attempts=settings.llm_max_attempts,
        )
        with session_factory() as session:
            save_result(session, result)
            session.commit()
        if result.output is None:
            counts["fallidas"] += 1
            print(f"✕ {bulletin.external_id}  {result.error}")
            continue
        counts["ok"] += 1
        counts["revisar"] += result.needs_review
        out = result.output
        flag = "  ← revisar" if result.needs_review else ""
        print(
            f"✓ {bulletin.external_id}  {out.categoria.value} · {out.tecnologia.value} · "
            f"confianza {out.confianza:.2f} (sin calibrar){flag}"
        )
    print(
        f"Clasificadas: {counts['ok']} (a revisar: {counts['revisar']}) · "
        f"fallidas: {counts['fallidas']}"
    )
    return 1 if counts["fallidas"] else 0


if __name__ == "__main__":
    sys.exit(main())
