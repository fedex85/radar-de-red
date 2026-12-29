"""Modelos de la base de datos."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from geoalchemy2 import Geometry, WKBElement, WKTElement
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.classification.taxonomy import Category, Technology
from app.projects.matching import MatchMethod

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class ScraperType(StrEnum):
    API = "api"
    HTML = "html"
    PDF = "pdf"
    FILE = "file"  # fichero descargable (CSV/XLSX) enlazado desde una web


class SourceStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    BROKEN = "broken"


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    EMPTY = "empty"  # la fuente no publicó nada ese día (p. ej. domingo en el BOE)
    FAILED = "failed"


def _values(enum: type[StrEnum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum)


class Source(Base):
    """Un boletín o web de la que se extraen datos."""

    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint(f"scraper_type IN ({_values(ScraperType)})", name="scraper_type"),
        CheckConstraint(f"status IN ({_values(SourceStatus)})", name="status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    base_url: Mapped[str] = mapped_column(Text)
    scraper_type: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), server_default=SourceStatus.ACTIVE.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    runs: Mapped[list["ScraperRun"]] = relationship(back_populates="source")


class ScraperRun(Base):
    """Una ejecución de un scraper: resultado, error y huella de lo descargado."""

    __tablename__ = "scraper_runs"
    __table_args__ = (
        CheckConstraint(f"status IN ({_values(RunStatus)})", name="status"),
        Index("ix_scraper_runs_source_started", "source_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    target_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), server_default=RunStatus.RUNNING.value)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    items_found: Mapped[int] = mapped_column(Integer, server_default="0")
    items_new: Mapped[int] = mapped_column(Integer, server_default="0")
    items_updated: Mapped[int] = mapped_column(Integer, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    payload_hash: Mapped[str | None] = mapped_column(String(64))
    # Solo se guarda si la ejecución falla, para poder diagnosticar el cambio de estructura.
    raw_payload: Mapped[str | None] = mapped_column(Text)

    source: Mapped[Source] = relationship(back_populates="runs")


class Bulletin(Base):
    """Una publicación de un boletín oficial."""

    __tablename__ = "bulletins"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_bulletins_source_external_id"),
        Index("ix_bulletins_published_on", "published_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(64))  # p. ej. BOE-B-2026-42004
    published_on: Mapped[date] = mapped_column(Date)
    section: Mapped[str] = mapped_column(String(16))
    department: Mapped[str] = mapped_column(String(255))
    epigraph: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    url_pdf: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    is_sample: Mapped[bool] = mapped_column(Boolean, server_default="false")
    first_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("scraper_runs.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CapacityKind(StrEnum):
    GENERATION = "generation"
    DEMAND = "demand"


class Substation(Base):
    """Subestación de un gestor de red. La ubicación se guarda en WGS84 (SRID 4326)."""

    __tablename__ = "substations"
    __table_args__ = (
        UniqueConstraint("operator_code", "code", name="uq_substations_operator_code"),
        Index("ix_substations_location", "location", postgresql_using="gist"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    operator_code: Mapped[str] = mapped_column(String(16))  # p. ej. R1-001 (i-DE)
    code: Mapped[str] = mapped_column(String(64))  # IDENTIFICADOR_SUBESTACION (Circular 8/2021)
    province: Mapped[str | None] = mapped_column(String(100))
    municipality: Mapped[str | None] = mapped_column(String(100))
    transport_node: Mapped[str | None] = mapped_column(String(100))  # nudo de afección en RdT
    location: Mapped[WKBElement] = mapped_column(Geometry("POINT", srid=4326, spatial_index=False))
    is_sample: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    nodes: Mapped[list["GridNode"]] = relationship(back_populates="substation")


class GridNode(Base):
    """Punto de conexión (barra) de una subestación a una tensión concreta."""

    __tablename__ = "grid_nodes"
    __table_args__ = (
        UniqueConstraint("substation_id", "code", name="uq_grid_nodes_substation_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    substation_id: Mapped[int] = mapped_column(ForeignKey("substations.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str | None] = mapped_column(String(255))
    voltage_kv: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    is_sample: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    substation: Mapped[Substation] = relationship(back_populates="nodes")


class CapacitySnapshot(Base):
    """Capacidad publicada para un punto de conexión en una fecha. Histórico: nunca se pisa."""

    __tablename__ = "capacity_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "node_id", "kind", "published_on", name="uq_capacity_snapshots_node_kind_date"
        ),
        CheckConstraint(f"kind IN ({_values(CapacityKind)})", name="kind"),
        CheckConstraint("available_mw >= 0", name="available_mw_non_negative"),
        Index("ix_capacity_snapshots_published_on", "published_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("grid_nodes.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))
    published_on: Mapped[date] = mapped_column(Date)
    available_mw: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    occupied_mw: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    pending_mw: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    regulatory_reserved: Mapped[bool] = mapped_column(Boolean)
    scc_limited: Mapped[bool | None] = mapped_column(Boolean)
    zero_star: Mapped[bool] = mapped_column(Boolean)
    positions_occupied: Mapped[int | None] = mapped_column(Integer)
    positions_free: Mapped[int | None] = mapped_column(Integer)
    comments: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("scraper_runs.id", ondelete="SET NULL"))
    is_sample: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ClassificationStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"  # el LLM falló o devolvió algo inválido: queda "sin clasificar"


class Classification(Base):
    """Clasificación de una publicación por un LLM. Se guarda todo lo necesario para auditarla."""

    __tablename__ = "classifications"
    __table_args__ = (
        CheckConstraint(f"status IN ({_values(ClassificationStatus)})", name="status"),
        CheckConstraint(f"category IN ({_values(Category)})", name="category"),
        CheckConstraint(f"technology IN ({_values(Technology)})", name="technology"),
        CheckConstraint(
            "model_confidence IS NULL OR model_confidence BETWEEN 0 AND 1",
            name="model_confidence_range",
        ),
        CheckConstraint(
            "calibrated_confidence IS NULL OR calibrated_confidence BETWEEN 0 AND 1",
            name="calibrated_confidence_range",
        ),
        CheckConstraint(
            "status <> 'ok' OR (category IS NOT NULL AND technology IS NOT NULL "
            "AND model_confidence IS NOT NULL)",
            name="ok_is_complete",
        ),
        Index("ix_classifications_bulletin_created", "bulletin_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bulletin_id: Mapped[int] = mapped_column(ForeignKey("bulletins.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16))
    category: Mapped[str | None] = mapped_column(String(64))
    technology: Mapped[str | None] = mapped_column(String(32))
    # La que dice el modelo de sí mismo (sin calibrar). La calibrada se rellenará cuando haya
    # revisiones humanas suficientes; mientras tanto la UI debe indicar "sin calibrar".
    model_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    calibrated_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    summary: Mapped[str | None] = mapped_column(Text)
    entities: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    needs_review: Mapped[bool] = mapped_column(Boolean, server_default="false")
    human_reviewed: Mapped[bool] = mapped_column(Boolean, server_default="false")
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(128))
    prompt_version: Mapped[str] = mapped_column(String(32))
    input_chars: Mapped[int] = mapped_column(Integer)
    input_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Project(Base):
    """Una instalación concreta, reunida a partir de las publicaciones que la mencionan."""

    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("case_key", "is_sample", name="uq_projects_case_key_sample"),
        CheckConstraint(f"stage IN ({_values(Category)})", name="stage"),
        CheckConstraint(f"technology IN ({_values(Technology)})", name="technology"),
        CheckConstraint("capacity_mw > 0", name="capacity_mw_positive"),
        Index("ix_projects_last_published_on", "last_published_on"),
        Index("ix_projects_location", "location", postgresql_using="gist"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    case_number: Mapped[str | None] = mapped_column(String(64))  # p. ej. PFOT-031-ALM
    case_key: Mapped[str | None] = mapped_column(String(200))
    promoter: Mapped[str | None] = mapped_column(String(255))
    technology: Mapped[str | None] = mapped_column(String(32))
    capacity_mw: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    municipality: Mapped[str | None] = mapped_column(String(100))
    province: Mapped[str | None] = mapped_column(String(100))
    # Centro del municipio, no la parcela.
    location: Mapped[WKBElement | WKTElement | None] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=False)
    )
    stage: Mapped[str] = mapped_column(String(64))  # categoría de la última publicación
    first_published_on: Mapped[date] = mapped_column(Date)
    last_published_on: Mapped[date] = mapped_column(Date)
    is_sample: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ProjectEvent(Base):
    """Publicación de un proyecto, con la regla que la vinculó (para poder auditarlo)."""

    __tablename__ = "project_events"
    __table_args__ = (
        CheckConstraint(f"match_method IN ({_values(MatchMethod)})", name="match_method"),
        Index("ix_project_events_project_id", "project_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    bulletin_id: Mapped[int] = mapped_column(
        ForeignKey("bulletins.id", ondelete="CASCADE"), unique=True
    )
    match_method: Mapped[str] = mapped_column(String(16))
    match_score: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Digest(Base):
    """Resumen por correo enviado. Sin direcciones: solo hasta dónde llega y cuántos salieron."""

    __tablename__ = "digests"

    id: Mapped[int] = mapped_column(primary_key=True)
    covers_since: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    covers_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
