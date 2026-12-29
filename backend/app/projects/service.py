"""Vincula cada publicación clasificada con su proyecto y mantiene los datos del proyecto."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from geoalchemy2 import WKTElement
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.classification.power import checked_megawatts
from app.classification.repository import current_classifications
from app.classification.taxonomy import Category
from app.geo import locate_entities
from app.models import Bulletin, ClassificationStatus, Project, ProjectEvent, Source
from app.projects.matching import (
    Candidate,
    MatchMethod,
    find_case_number,
    find_match,
    quoted_name,
)

logger = logging.getLogger(__name__)

# Trámites de una instalación concreta. Normativa y concursos no crean proyectos.
PROJECT_CATEGORIES = (
    Category.INFORMACION_PUBLICA,
    Category.AUTORIZACION_ADMINISTRATIVA_PREVIA,
    Category.AUTORIZACION_CONSTRUCCION,
    Category.DECLARACION_UTILIDAD_PUBLICA,
    Category.EVALUACION_AMBIENTAL,
)
# El expediente aparece en el título o en los primeros párrafos.
TEXT_PREFIX = 3000
# Los boletines autonómicos no suelen decir en qué provincia están: se da por sabido.
SOURCE_PROVINCE = {"bopa": "Asturias"}
_LOCK_ID = 52_401  # identificador arbitrario del bloqueo de esta tarea en PostgreSQL


@dataclass(frozen=True)
class LinkSummary:
    created: int = 0  # proyectos nuevos
    linked: int = 0  # publicaciones añadidas a un proyecto que ya existía
    unidentified: int = 0  # sin nombre ni expediente: no se puede saber qué proyecto es


@dataclass(frozen=True)
class _Publication:
    bulletin_id: int
    published_on: date
    category: str
    entities: Mapping[str, object]
    candidate: Candidate


def _text(entities: Mapping[str, object], key: str) -> str | None:
    value = entities.get(key)
    return value.strip() or None if isinstance(value, str) else None


def _publications(session: Session) -> list[_Publication]:
    """Publicaciones de proyectos con su clasificación vigente, de la más antigua a la más nueva."""
    current = current_classifications()
    rows = session.execute(
        select(
            Bulletin.id,
            Bulletin.published_on,
            Bulletin.title,
            Bulletin.department,
            Bulletin.is_sample,
            func.left(Bulletin.text, TEXT_PREFIX).label("text"),
            Source.code.label("source"),
            current.c.category,
            current.c.technology,
            current.c.entities,
        )
        .join(Source, Source.id == Bulletin.source_id)
        .join(current, current.c.bulletin_id == Bulletin.id)
        .where(
            current.c.status == ClassificationStatus.OK.value,
            current.c.category.in_([category.value for category in PROJECT_CATEGORIES]),
        )
        .order_by(Bulletin.published_on, Bulletin.id)
    )
    result = []
    for row in rows:
        entities = dict(row.entities or {})
        entities["provincia"] = _text(entities, "provincia") or SOURCE_PROVINCE.get(row.source)
        result.append(
            _Publication(
                bulletin_id=row.id,
                published_on=row.published_on,
                category=row.category,
                entities=entities,
                candidate=Candidate(
                    case=find_case_number(row.title, row.text, row.department),
                    name=_text(entities, "proyecto") or quoted_name(row.title),
                    promoter=_text(entities, "promotor"),
                    province=_text(entities, "provincia"),
                    technology=row.technology,
                    megawatts=checked_megawatts(entities, f"{row.title}\n{row.text or ''}"),
                    is_sample=row.is_sample,
                ),
            )
        )
    return result


def _refresh(project: Project, publications: list[_Publication]) -> None:
    """Datos del proyecto: el más reciente que conste de cada uno."""
    newest = publications[::-1]
    candidates = [publication.candidate for publication in newest]
    case = next((c.case for c in candidates if c.case), None)
    technologies = [c.technology for c in candidates if c.technology]
    power = next((c.megawatts for c in candidates if c.megawatts), None)
    place = next((p for p in (locate_entities(n.entities) for n in newest) if p), None)

    project.case_number = case.label if case else None
    project.case_key = case.key if case else None
    project.name = (
        next((c.name for c in candidates if c.name), None)
        or f"Expediente {case.label if case else 'desconocido'}"
    )[:255]
    project.promoter = next((c.promoter for c in candidates if c.promoter), None)
    project.technology = next((t for t in technologies if t != "otra"), None) or (
        technologies[0] if technologies else None
    )
    project.capacity_mw = Decimal(str(round(power, 3))) if power else None
    project.municipality = place.municipality if place else None
    project.province = (
        place.province if place else next((c.province for c in candidates if c.province), None)
    )
    project.location = WKTElement(f"POINT({place.lon} {place.lat})", srid=4326) if place else None
    project.stage = newest[0].category
    project.first_published_on = publications[0].published_on
    project.last_published_on = newest[0].published_on
    project.is_sample = candidates[0].is_sample


def _release_duplicates(
    session: Session, members: dict[int, list[_Publication]], linked_ids: set[int]
) -> None:
    """Suelta las publicaciones cuyo expediente ya es de un proyecto anterior.

    Pasa cuando el texto, donde estaba el expediente, se descargó después de crear el proyecto. Se
    vuelven a emparejar en esta misma pasada.
    """
    owners: dict[tuple[str, bool], int] = {}
    for project_id in sorted(members):
        for publication in list(members[project_id]):
            case = publication.candidate.case
            if case is None:
                continue
            owner = owners.setdefault((case.key, publication.candidate.is_sample), project_id)
            if owner != project_id:
                members[project_id].remove(publication)
                linked_ids.discard(publication.bulletin_id)
                session.execute(
                    delete(ProjectEvent).where(ProjectEvent.bulletin_id == publication.bulletin_id)
                )


def link_projects(session: Session, *, rebuild: bool = False) -> LinkSummary:
    """Vincula lo pendiente y actualiza los proyectos. Repetirlo no cambia nada.

    Lo ya vinculado no se vuelve a emparejar, para que los identificadores sean estables.
    `rebuild` empieza de cero: es para cuando cambian las reglas.
    """
    # La tarea del worker y la CLI podrían coincidir: la segunda espera a la primera.
    session.execute(select(func.pg_advisory_xact_lock(_LOCK_ID)))
    # Al reagrupar se conserva cuándo se vio cada anuncio: si no, el resumen por correo los
    # contaría todos como novedades.
    seen: dict[int, datetime] = {}
    if rebuild:
        seen = {
            event.bulletin_id: event.created_at for event in session.scalars(select(ProjectEvent))
        }
        session.execute(delete(Project))
        session.expunge_all()

    publications = {p.bulletin_id: p for p in _publications(session)}
    # Una nueva clasificación puede decir que ya no es un proyecto.
    session.execute(delete(ProjectEvent).where(ProjectEvent.bulletin_id.not_in(publications)))

    projects = {project.id: project for project in session.scalars(select(Project))}
    members: dict[int, list[_Publication]] = {project_id: [] for project_id in projects}
    linked_ids: set[int] = set()
    for event in session.scalars(select(ProjectEvent)):
        members[event.project_id].append(publications[event.bulletin_id])
        linked_ids.add(event.bulletin_id)

    _release_duplicates(session, members, linked_ids)

    created = linked = unidentified = 0
    for publication in publications.values():
        if publication.bulletin_id in linked_ids:
            continue
        candidate = publication.candidate
        if candidate.name is None and candidate.case is None:
            unidentified += 1
            continue
        match = find_match(
            candidate, {key: [p.candidate for p in group] for key, group in members.items()}
        )
        if match:
            project_id, method, score = match
            linked += 1
        else:
            project = Project()
            _refresh(project, [publication])
            session.add(project)
            session.flush()
            project_id, method, score = project.id, MatchMethod.NEW, 1.0
            projects[project_id] = project
            members[project_id] = []
            created += 1
        members[project_id].append(publication)
        session.add(
            ProjectEvent(
                project_id=project_id,
                bulletin_id=publication.bulletin_id,
                match_method=method.value,
                match_score=Decimal(str(round(score, 3))),
                created_at=seen.get(publication.bulletin_id, func.now()),
            )
        )

    for project_id, group in members.items():
        if group:
            group.sort(key=lambda p: (p.published_on, p.bulletin_id))
            _refresh(projects[project_id], group)
        else:
            session.delete(projects[project_id])
    session.flush()
    return LinkSummary(created=created, linked=linked, unidentified=unidentified)


def run(session_factory: sessionmaker[Session], *, rebuild: bool = False) -> LinkSummary:
    with session_factory() as session:
        summary = link_projects(session, rebuild=rebuild)
        session.commit()
    logger.info(
        "projects.linked",
        extra={
            "projects_created": summary.created,
            "linked": summary.linked,
            "unidentified": summary.unidentified,
        },
    )
    return summary
