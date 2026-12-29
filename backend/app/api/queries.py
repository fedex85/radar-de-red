"""Consultas de lectura para la API. Todo con SQLAlchemy Core: sin SQL construido a mano."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, and_, false, func, select, true
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.api import schemas
from app.capacity_levels import capacity_level
from app.classification.power import checked_megawatts
from app.classification.repository import current_classifications
from app.classification.taxonomy import Category
from app.geo import locate_entities
from app.models import (
    Bulletin,
    CapacityKind,
    CapacitySnapshot,
    ClassificationStatus,
    GridNode,
    Project,
    ProjectEvent,
    RunStatus,
    ScraperRun,
    Source,
    Substation,
)
from app.scrapers.base import ScraperError, StructureChangedError

BBox = tuple[float, float, float, float]


def _latest_snapshots() -> Any:
    """Último dato de capacidad de generación de cada punto de conexión (DISTINCT ON)."""
    return (
        select(CapacitySnapshot)
        .where(CapacitySnapshot.kind == CapacityKind.GENERATION.value)
        .ext(distinct_on(CapacitySnapshot.node_id))
        .order_by(CapacitySnapshot.node_id, CapacitySnapshot.published_on.desc())
        .subquery()
    )


def _substation_query(
    bbox: BBox | None, substation_id: int | None = None
) -> Select[*tuple[Any, ...]]:
    latest = _latest_snapshots()
    statement: Select[*tuple[Any, ...]] = (
        select(
            Substation.id,
            Substation.code,
            Substation.operator_code,
            Substation.province,
            Substation.municipality,
            Substation.transport_node,
            Substation.is_sample,
            func.ST_X(Substation.location).label("lon"),
            func.ST_Y(Substation.location).label("lat"),
            func.count(latest.c.id).label("nodes"),
            func.max(latest.c.available_mw).label("max_available_mw"),
            func.sum(latest.c.available_mw).label("total_available_mw"),
            func.coalesce(func.bool_or(latest.c.regulatory_reserved), false()).label("reserved"),
            func.max(latest.c.published_on).label("published_on"),
            func.max(latest.c.source_url).label("source_url"),
        )
        .join(GridNode, GridNode.substation_id == Substation.id)
        .outerjoin(latest, latest.c.node_id == GridNode.id)
        .group_by(Substation.id)
        .order_by(Substation.id)
    )
    if bbox is not None:
        min_lon, min_lat, max_lon, max_lat = bbox
        envelope = func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326)
        statement = statement.where(Substation.location.op("&&")(envelope))
    if substation_id is not None:
        statement = statement.where(Substation.id == substation_id)
    return statement


def _float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _feature(row: Any) -> schemas.SubstationFeature:
    return schemas.SubstationFeature(
        id=row.id,
        # 5 decimales ≈ 1 m: suficiente para un mapa y reduce el tamaño de la respuesta.
        geometry=schemas.PointGeometry(coordinates=(round(row.lon, 5), round(row.lat, 5))),
        properties=schemas.SubstationProperties(
            id=row.id,
            code=row.code,
            operator_code=row.operator_code,
            province=row.province,
            municipality=row.municipality,
            transport_node=row.transport_node,
            nodes=row.nodes,
            max_available_mw=_float(row.max_available_mw),
            total_available_mw=_float(row.total_available_mw),
            level=capacity_level(row.max_available_mw),
            regulatory_reserved=row.reserved,
            published_on=row.published_on,
            source_url=row.source_url,
            is_sample=row.is_sample,
        ),
    )


def substations(session: Session, bbox: BBox | None) -> schemas.SubstationCollection:
    rows = session.execute(_substation_query(bbox)).all()
    return schemas.SubstationCollection(features=[_feature(row) for row in rows])


def substation_detail(session: Session, substation_id: int) -> schemas.SubstationDetail | None:
    row = session.execute(_substation_query(None, substation_id)).one_or_none()
    if row is None:
        return None
    nodes = session.scalars(
        select(GridNode)
        .where(GridNode.substation_id == substation_id)
        .order_by(GridNode.voltage_kv.desc(), GridNode.code)
    ).all()
    history = session.scalars(
        select(CapacitySnapshot)
        .where(
            CapacitySnapshot.node_id.in_([node.id for node in nodes]),
            CapacitySnapshot.kind == CapacityKind.GENERATION.value,
        )
        .order_by(CapacitySnapshot.published_on.desc())
    ).all()
    by_node: dict[int, list[CapacitySnapshot]] = {}
    for snapshot in history:
        by_node.setdefault(snapshot.node_id, []).append(snapshot)

    details = []
    for node in nodes:
        snapshots = by_node.get(node.id, [])
        latest = snapshots[0] if snapshots else None
        details.append(
            schemas.NodeDetail(
                id=node.id,
                code=node.code,
                name=node.name,
                voltage_kv=float(node.voltage_kv),
                regulatory_reserved=latest.regulatory_reserved if latest else None,
                zero_star=latest.zero_star if latest else None,
                scc_limited=latest.scc_limited if latest else None,
                comments=latest.comments if latest else None,
                history=[
                    schemas.CapacityPoint(
                        published_on=s.published_on,
                        available_mw=float(s.available_mw),
                        occupied_mw=_float(s.occupied_mw),
                        pending_mw=_float(s.pending_mw),
                    )
                    for s in snapshots
                ],
            )
        )
    return schemas.SubstationDetail(feature=_feature(row), nodes=details)


def bulletins(
    session: Session,
    *,
    limit: int,
    offset: int,
    category: str | None,
    needs_review: bool | None,
    include_irrelevant: bool,
) -> schemas.BulletinPage:
    latest = current_classifications()
    conditions = []
    if category is not None:
        conditions.append(latest.c.category == category)
    if needs_review is not None:
        conditions.append(latest.c.needs_review.is_(needs_review))
    if not include_irrelevant:
        conditions.append(func.coalesce(latest.c.category, "") != Category.NO_RELEVANTE.value)
    where = and_(true(), *conditions)

    base = (
        select(
            Bulletin,
            Source.code.label("source_code"),
            ProjectEvent.project_id.label("project_id"),
            latest,
        )
        .join(Source, Source.id == Bulletin.source_id)
        .outerjoin(latest, latest.c.bulletin_id == Bulletin.id)
        .outerjoin(ProjectEvent, ProjectEvent.bulletin_id == Bulletin.id)
        .where(where)
    )
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.execute(
        base.order_by(Bulletin.published_on.desc(), Bulletin.id.desc()).limit(limit).offset(offset)
    ).all()

    items = []
    for row in rows:
        bulletin: Bulletin = row.Bulletin
        classification = None
        place = locate_entities(row.entities)
        if row.status is not None:
            classification = schemas.ClassificationOut(
                status=row.status,
                category=row.category,
                technology=row.technology,
                model_confidence=_float(row.model_confidence),
                calibrated_confidence=_float(row.calibrated_confidence),
                needs_review=row.needs_review,
                summary=row.summary,
                entities=row.entities,
                provider=row.provider,
                model=row.model,
                prompt_version=row.prompt_version,
                created_at=row.created_at,
            )
        items.append(
            schemas.BulletinOut(
                id=bulletin.id,
                source=row.source_code,
                external_id=bulletin.external_id,
                published_on=bulletin.published_on,
                section=bulletin.section,
                department=bulletin.department,
                title=bulletin.title,
                url=bulletin.url,
                is_sample=bulletin.is_sample,
                project_id=row.project_id,
                classification=classification,
                capacity_mw=checked_megawatts(
                    row.entities, f"{bulletin.title}\n{bulletin.text or ''}"
                ),
                location=schemas.LocationOut(
                    municipality=place.municipality,
                    province=place.province,
                    lon=place.lon,
                    lat=place.lat,
                )
                if place
                else None,
            )
        )
    return schemas.BulletinPage(items=items, total=total, limit=limit, offset=offset)


def projects(
    session: Session, *, limit: int, offset: int, technology: str | None
) -> schemas.ProjectPage:
    statement = select(
        Project,
        func.ST_X(Project.location).label("lon"),
        func.ST_Y(Project.location).label("lat"),
    )
    count = select(func.count()).select_from(Project)
    if technology is not None:
        statement = statement.where(Project.technology == technology)
        count = count.where(Project.technology == technology)
    rows = session.execute(
        statement.order_by(Project.last_published_on.desc(), Project.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    current = current_classifications()
    events: dict[int, list[schemas.ProjectEventOut]] = {}
    for event in session.execute(
        select(
            ProjectEvent.project_id,
            ProjectEvent.match_method,
            Bulletin.id,
            Bulletin.external_id,
            Bulletin.published_on,
            Bulletin.title,
            Bulletin.url,
            Source.code.label("source"),
            current.c.category,
            current.c.summary,
            current.c.needs_review,
        )
        .join(Bulletin, Bulletin.id == ProjectEvent.bulletin_id)
        .join(Source, Source.id == Bulletin.source_id)
        .join(current, current.c.bulletin_id == Bulletin.id)
        .where(ProjectEvent.project_id.in_([row.Project.id for row in rows]))
        .order_by(Bulletin.published_on.desc(), Bulletin.id.desc())
    ):
        events.setdefault(event.project_id, []).append(
            schemas.ProjectEventOut(
                bulletin_id=event.id,
                source=event.source,
                external_id=event.external_id,
                published_on=event.published_on,
                title=event.title,
                url=event.url,
                category=event.category,
                summary=event.summary,
                needs_review=event.needs_review,
                match_method=event.match_method,
            )
        )

    items = []
    for row in rows:
        project: Project = row.Project
        items.append(
            schemas.ProjectOut(
                id=project.id,
                name=project.name,
                case_number=project.case_number,
                promoter=project.promoter,
                technology=project.technology,
                capacity_mw=_float(project.capacity_mw),
                municipality=project.municipality,
                province=project.province,
                coordinates=(row.lon, row.lat) if row.lon is not None else None,
                stage=project.stage,
                first_published_on=project.first_published_on,
                last_published_on=project.last_published_on,
                is_sample=project.is_sample,
                events=events.get(project.id, []),
            )
        )
    return schemas.ProjectPage(
        items=items, total=session.scalar(count) or 0, limit=limit, offset=offset
    )


def stats(session: Session, *, today: date, review_threshold: float) -> schemas.Stats:
    latest = _latest_snapshots()
    capacity = session.execute(
        select(
            func.count(latest.c.id),
            func.count(latest.c.id).filter(latest.c.available_mw <= 0),
            func.coalesce(func.sum(latest.c.available_mw), 0),
            func.max(latest.c.published_on),
        )
    ).one()
    per_substation = (
        select(func.max(latest.c.available_mw).label("best"))
        .select_from(latest)
        .join(GridNode, GridNode.id == latest.c.node_id)
        .group_by(GridNode.substation_id)
        .subquery()
    )
    with_capacity = (
        session.scalar(
            select(func.count()).select_from(per_substation).where(per_substation.c.best > 0)
        )
        or 0
    )
    classes = current_classifications()
    classification = session.execute(
        select(
            func.count(classes.c.id).filter(classes.c.status == ClassificationStatus.OK.value),
            func.count(classes.c.id).filter(
                classes.c.status == ClassificationStatus.OK.value, classes.c.needs_review
            ),
        )
    ).one()
    total_bulletins = session.scalar(select(func.count()).select_from(Bulletin)) or 0
    recent = (
        session.scalar(
            select(func.count())
            .select_from(Bulletin)
            .outerjoin(classes, classes.c.bulletin_id == Bulletin.id)
            .where(
                Bulletin.published_on >= today - timedelta(days=30),
                func.coalesce(classes.c.category, "") != Category.NO_RELEVANTE.value,
            )
        )
        or 0
    )
    return schemas.Stats(
        substations=session.scalar(select(func.count()).select_from(Substation)) or 0,
        substations_with_capacity=with_capacity,
        nodes=capacity[0],
        nodes_exhausted=capacity[1],
        available_mw_total=float(capacity[2]),
        capacity_published_on=capacity[3],
        bulletins=total_bulletins,
        bulletins_last_30_days=recent,
        classified=classification[0],
        pending_review=classification[1],
        unclassified=total_bulletins - classification[0],
        review_threshold=review_threshold,
    )


def _public_error(error: str | None) -> str | None:
    """Motivo del fallo apto para el panel, que es público.

    Los errores previstos se escriben para que los lea una persona. Los demás pueden llevar
    direcciones o consultas internas: el detalle queda en la base de datos y en los registros.
    """
    if error is None:
        return None
    kind, _, message = error.partition(": ")
    if kind in {ScraperError.__name__, StructureChangedError.__name__}:
        return message
    if kind.endswith(("Timeout", "ConnectError", "ReadError", "ProtocolError")):
        return "La fuente no respondió"
    return "Error interno: consulta los registros"


def scraper_statuses(session: Session) -> list[schemas.ScraperStatus]:
    latest_run = (
        select(ScraperRun)
        .ext(distinct_on(ScraperRun.source_id))
        .order_by(ScraperRun.source_id, ScraperRun.started_at.desc(), ScraperRun.id.desc())
        .subquery()
    )
    last_success = (
        select(ScraperRun.source_id, func.max(ScraperRun.finished_at).label("at"))
        .where(ScraperRun.status.in_([RunStatus.SUCCESS.value, RunStatus.EMPTY.value]))
        .group_by(ScraperRun.source_id)
        .subquery()
    )
    rows = session.execute(
        select(Source, latest_run, last_success.c.at.label("last_success_at"))
        .outerjoin(latest_run, latest_run.c.source_id == Source.id)
        .outerjoin(last_success, last_success.c.source_id == Source.id)
        .order_by(Source.code)
    ).all()
    result = []
    for row in rows:
        source: Source = row.Source
        run = None
        if row.started_at is not None:
            run = schemas.RunOut(
                status=row.status,
                target_date=row.target_date,
                started_at=row.started_at,
                finished_at=row.finished_at,
                duration_ms=row.duration_ms,
                items_found=row.items_found,
                items_new=row.items_new,
                error=_public_error(row.error),
            )
        result.append(
            schemas.ScraperStatus(
                code=source.code,
                name=source.name,
                scraper_type=source.scraper_type,
                status=source.status,
                last_run=run,
                last_success_at=row.last_success_at,
            )
        )
    return result
