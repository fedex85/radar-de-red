"""Clasifica con IA las publicaciones pendientes.

python -m app.classification                 # hasta 20 pendientes
python -m app.classification --limit 100
python -m app.classification --list-models   # modelos disponibles ahora en Groq
"""

import argparse
import sys

from sqlalchemy.orm import sessionmaker

from app.classification.classifier import ClassificationResult
from app.classification.llm import GroqClient, LLMError
from app.classification.prompt import PROMPT_VERSION
from app.classification.service import ConfigError, build_client, classify_pending
from app.config import get_settings
from app.db import get_engine
from app.logging_config import configure_logging
from app.models import Bulletin


def _print_result(bulletin: Bulletin, result: ClassificationResult) -> None:
    if result.output is None:
        print(f"✕ {bulletin.external_id}  {result.error}")
        return
    out = result.output
    flag = "  ← revisar" if result.needs_review else ""
    print(
        f"✓ {bulletin.external_id}  {out.categoria.value} · {out.tecnologia.value} · "
        f"confianza {out.confianza:.2f} (sin calibrar){flag}"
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
    print(f"{llm.provider}/{llm.model} · prompt {PROMPT_VERSION}")
    summary = classify_pending(
        session_factory, llm, settings, limit=args.limit, on_result=_print_result
    )
    print(
        f"Clasificadas: {summary.ok} de {summary.pending} (a revisar: {summary.to_review}) · "
        f"fallidas: {summary.failed}"
    )
    if summary.quota_exceeded:
        print(
            f"Cupo del LLM agotado: quedan {summary.remaining} sin clasificar. "
            "Lo ya hecho está guardado; vuelve a lanzarlo más tarde."
        )
    return 1 if summary.failed or summary.quota_exceeded else 0


if __name__ == "__main__":
    sys.exit(main())
