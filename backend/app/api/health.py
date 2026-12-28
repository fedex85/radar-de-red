"""Endpoint de salud: comprueba que la API responde y que PostGIS está disponible."""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.db import get_session

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


class DatabaseStatus(BaseModel):
    ok: bool
    postgis_version: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    database: DatabaseStatus


def database_status(session: Annotated[Session, Depends(get_session)]) -> DatabaseStatus:
    try:
        version = session.execute(text("SELECT PostGIS_Version()")).scalar_one()
    except SQLAlchemyError as exc:
        logger.warning("health.database_unavailable", extra={"error": type(exc).__name__})
        return DatabaseStatus(ok=False)
    return DatabaseStatus(ok=True, postgis_version=str(version))


@router.get("/health")
def health(
    response: Response,
    db: Annotated[DatabaseStatus, Depends(database_status)],
) -> HealthResponse:
    if not db.ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if db.ok else "degraded",
        version=__version__,
        database=db,
    )
