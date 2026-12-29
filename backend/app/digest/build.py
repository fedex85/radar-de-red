"""Reúne las novedades de un periodo a partir de la base de datos."""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.classification.repository import current_classifications
from app.config import Settings
from app.models import (
    Bulletin,
    CapacityKind,
    CapacitySnapshot,
    Digest,
    GridNode,
    Project,
    ProjectEvent,
    Source,
    Substation,
)
from app.projects.matching import MatchMethod
from app.text import fold

FIRST_PERIOD = timedelta(days=1)
# Si estuvo apagado un mes, un correo con todo lo atrasado no lo leería nadie.
MAX_PERIOD = timedelta(days=7)


@dataclass(frozen=True)
class ProjectNews:
    name: str
    promoter: str | None
    technology: str | None
    megawatts: float | None
    place: str | None
    stage: str
    published_on: date
    source: str
    url: str
    needs_review: bool


@dataclass(frozen=True)
class CapacityChange:
    place: str
    code: str
    before_mw: float
    after_mw: float
    published_on: date


@dataclass(frozen=True)
class DigestContent:
    since: datetime
    until: datetime
    new_projects: list[ProjectNews] = field(default_factory=list)
    progress: list[ProjectNews] = field(default_factory=list)
    released: list[CapacityChange] = field(default_factory=list)  # de 0 MW a tener capacidad
    exhausted: list[CapacityChange] = field(default_factory=list)  # de tener capacidad a 0 MW

    @property
    def is_empty(self) -> bool:
        return not (self.new_projects or self.progress or self.released or self.exhausted)


def period_start(session: Session, now: datetime) -> datetime:
    """Desde el último resumen enviado, para no repetir ni saltarse novedades."""
    last = session.scalar(select(func.max(Digest.covers_until)))
    return max(last, now - MAX_PERIOD) if last else now - FIRST_PERIOD


def _in_provinces(province: str | None, wanted: frozenset[str]) -> bool:
    if not wanted:
        return True
    # Los nombres bilingües ("València/Valencia") valen por cualquiera de los dos.
    return any(fold(part) in wanted for part in (province or "").split("/"))


def _project_news(
    session: Session, since: datetime, until: datetime, settings: Settings
) -> tuple[list[ProjectNews], list[ProjectNews]]:
    current = current_classifications()
    rows = session.execute(
        select(
            Project,
            ProjectEvent.match_method,
            Bulletin,
            Source.code,
            current.c.category,
            current.c.needs_review,
        )
        .join(ProjectEvent, ProjectEvent.project_id == Project.id)
        .join(Bulletin, Bulletin.id == ProjectEvent.bulletin_id)
        .join(Source, Source.id == Bulletin.source_id)
        .join(current, current.c.bulletin_id == Bulletin.id)
        .where(ProjectEvent.created_at > since, ProjectEvent.created_at <= until)
        .where(Project.is_sample.is_(False))
        .order_by(Bulletin.published_on.desc(), Bulletin.id.desc())
    )
    wanted = settings.digest_province_set
    technologies = settings.digest_technology_set
    # Una línea por proyecto, con su anuncio más reciente del periodo.
    latest: dict[int, ProjectNews] = {}
    created: set[int] = set()
    for project, method, bulletin, source, category, needs_review in rows:
        if not _in_provinces(project.province, wanted):
            continue
        if technologies and project.technology not in technologies:
            continue
        if method == MatchMethod.NEW.value:
            created.add(project.id)
        place = ", ".join(part for part in (project.municipality, project.province) if part)
        latest.setdefault(
            project.id,
            ProjectNews(
                name=project.name,
                promoter=project.promoter,
                technology=project.technology,
                megawatts=float(project.capacity_mw) if project.capacity_mw else None,
                place=place or None,
                stage=category,
                published_on=bulletin.published_on,
                source=source,
                url=bulletin.url,
                needs_review=needs_review,
            ),
        )
    new = [news for key, news in latest.items() if key in created]
    progress = [news for key, news in latest.items() if key not in created]
    new.sort(key=lambda news: news.megawatts or 0, reverse=True)
    return new, progress


def _capacity_changes(
    session: Session, since: datetime, until: datetime, wanted: frozenset[str]
) -> tuple[list[CapacityChange], list[CapacityChange]]:
    """Subestaciones que pasan de no tener capacidad a tenerla, o al revés."""
    ranked = (
        select(
            CapacitySnapshot.node_id,
            CapacitySnapshot.available_mw,
            CapacitySnapshot.published_on,
            CapacitySnapshot.created_at,
            func.row_number()
            .over(
                partition_by=CapacitySnapshot.node_id,
                order_by=CapacitySnapshot.published_on.desc(),
            )
            .label("position"),
        )
        .where(
            CapacitySnapshot.kind == CapacityKind.GENERATION.value,
            CapacitySnapshot.is_sample.is_(False),
        )
        .subquery()
    )
    after, before = ranked.alias("after"), ranked.alias("before")
    rows: Any = session.execute(
        select(
            Substation.code,
            Substation.municipality,
            Substation.province,
            func.max(before.c.available_mw).label("before_mw"),
            func.max(after.c.available_mw).label("after_mw"),
            func.max(after.c.published_on).label("published_on"),
        )
        .join(GridNode, GridNode.substation_id == Substation.id)
        .join(after, (after.c.node_id == GridNode.id) & (after.c.position == 1))
        .join(before, (before.c.node_id == GridNode.id) & (before.c.position == 2))
        .where(after.c.created_at > since, after.c.created_at <= until)
        .group_by(Substation.id)
    )
    released: list[CapacityChange] = []
    exhausted: list[CapacityChange] = []
    for row in rows:
        if not _in_provinces(row.province, wanted) or (row.before_mw > 0) == (row.after_mw > 0):
            continue
        place = ", ".join(part for part in (row.municipality, row.province) if part)
        change = CapacityChange(
            place=place or f"Subestación {row.code}",
            code=row.code,
            before_mw=float(row.before_mw),
            after_mw=float(row.after_mw),
            published_on=row.published_on,
        )
        (released if row.after_mw > 0 else exhausted).append(change)
    released.sort(key=lambda change: change.after_mw, reverse=True)
    exhausted.sort(key=lambda change: change.before_mw, reverse=True)
    return released, exhausted


def build_digest(
    session: Session, settings: Settings, *, since: datetime, until: datetime
) -> DigestContent:
    new, progress = _project_news(session, since, until, settings)
    released, exhausted = _capacity_changes(session, since, until, settings.digest_province_set)
    return DigestContent(since, until, new, progress, released, exhausted)
