"""API de lectura del panel: /api/v1/…"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.api import queries, schemas
from app.classification.taxonomy import Category, Technology
from app.clock import today
from app.config import get_settings
from app.db import get_session

router = APIRouter(prefix="/api/v1")
DbSession = Annotated[Session, Depends(get_session)]
# Con límites: un entero que no cabe en PostgreSQL daría un error 500.
Offset = Annotated[int, Query(ge=0, le=100_000)]
RowId = Annotated[int, Path(ge=1, le=2**31 - 1)]


def parse_bbox(bbox: str | None) -> queries.BBox | None:
    if bbox is None:
        return None
    try:
        min_lon, min_lat, max_lon, max_lat = (float(part) for part in bbox.split(","))
    except ValueError as exc:
        raise HTTPException(422, "bbox debe ser min_lon,min_lat,max_lon,max_lat") from exc
    valid = -180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90
    if not valid:
        raise HTTPException(422, "bbox fuera de rango o con mínimos mayores que máximos")
    return (min_lon, min_lat, max_lon, max_lat)


@router.get("/substations", tags=["capacidad"])
def list_substations(
    session: DbSession,
    bbox: Annotated[
        str | None, Query(description="min_lon,min_lat,max_lon,max_lat (WGS84)")
    ] = None,
) -> schemas.SubstationCollection:
    """Subestaciones en GeoJSON con su nivel de capacidad de generación más reciente."""
    return queries.substations(session, parse_bbox(bbox))


@router.get("/substations/{substation_id}", tags=["capacidad"])
def get_substation(substation_id: RowId, session: DbSession) -> schemas.SubstationDetail:
    """Detalle de una subestación: puntos de conexión e histórico de capacidad."""
    detail = queries.substation_detail(session, substation_id)
    if detail is None:
        raise HTTPException(404, "Subestación no encontrada")
    return detail


@router.get("/bulletins", tags=["boletines"])
def list_bulletins(
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Offset = 0,
    category: Category | None = None,
    needs_review: bool | None = None,
    include_irrelevant: bool = False,
) -> schemas.BulletinPage:
    """Publicaciones con su clasificación más reciente, de la más nueva a la más antigua."""
    return queries.bulletins(
        session,
        limit=limit,
        offset=offset,
        category=category.value if category else None,
        needs_review=needs_review,
        include_irrelevant=include_irrelevant,
    )


@router.get("/projects", tags=["proyectos"])
def list_projects(
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Offset = 0,
    technology: Technology | None = None,
) -> schemas.ProjectPage:
    """Proyectos con sus publicaciones, del último publicado al más antiguo."""
    return queries.projects(
        session, limit=limit, offset=offset, technology=technology.value if technology else None
    )


@router.get("/stats", tags=["panel"])
def get_stats(session: DbSession) -> schemas.Stats:
    """KPIs del panel."""
    return queries.stats(session, today=today(), review_threshold=get_settings().review_threshold)


@router.get("/scrapers", tags=["panel"])
def list_scrapers(session: DbSession) -> list[schemas.ScraperStatus]:
    """Estado de cada fuente: última ejecución y último éxito."""
    return queries.scraper_statuses(session)
