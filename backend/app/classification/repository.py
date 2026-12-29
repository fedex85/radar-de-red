"""Qué falta por clasificar y cómo se guarda cada resultado."""

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.classification.classifier import ClassificationResult
from app.models import Bulletin, Classification, ClassificationStatus

MAX_FAILURES = 5


def current_classifications() -> Any:
    """Clasificación vigente de cada publicación: la última correcta o, si no hay, el último fallo.

    Al cambiar de prompt se reclasifica todo, y un fallo entonces no debe ocultar la anterior.
    """
    is_ok = Classification.status == ClassificationStatus.OK.value
    return (
        select(Classification)
        .ext(distinct_on(Classification.bulletin_id))
        .order_by(
            Classification.bulletin_id,
            is_ok.desc(),
            Classification.created_at.desc(),
            Classification.id.desc(),
        )
        .subquery()
    )


def pending_bulletins(
    session: Session, *, prompt_version: str, model: str, limit: int
) -> list[Bulletin]:
    """Publicaciones sin una clasificación correcta para esta versión de prompt y modelo.

    Las que fallaron vuelven a salir, hasta MAX_FAILURES: insistir siempre con un anuncio que el
    modelo no resuelve gastaría cupo cada día. Si cambia el texto, se empieza de cero.
    """

    def attempts(status: ClassificationStatus) -> Any:
        return (
            select(func.count())
            .select_from(Classification)
            .where(
                Classification.bulletin_id == Bulletin.id,
                Classification.status == status.value,
                Classification.prompt_version == prompt_version,
                Classification.model == model,
                Classification.created_at >= Bulletin.updated_at,
            )
            .scalar_subquery()
        )

    statement = (
        select(Bulletin)
        .where(
            attempts(ClassificationStatus.OK) == 0,
            attempts(ClassificationStatus.FAILED) < MAX_FAILURES,
        )
        .order_by(Bulletin.published_on.desc(), Bulletin.id)
        .limit(limit)
    )
    return list(session.scalars(statement))


def save_result(session: Session, result: ClassificationResult) -> Classification:
    output = result.output
    row = Classification(
        bulletin_id=result.bulletin_id,
        status=(ClassificationStatus.OK if output else ClassificationStatus.FAILED).value,
        category=output.categoria.value if output else None,
        technology=output.tecnologia.value if output else None,
        model_confidence=Decimal(str(round(output.confianza, 3))) if output else None,
        summary=output.resumen if output else None,
        entities=output.entidades.model_dump() if output else None,
        needs_review=result.needs_review,
        provider=result.provider,
        model=result.model,
        prompt_version=result.prompt_version,
        input_chars=result.input_chars,
        input_hash=result.input_hash,
        attempts=result.attempts,
        latency_ms=result.latency_ms,
        error=result.error,
    )
    session.add(row)
    session.flush()
    return row
