"""Modelos de respuesta de la API. De aquí sale el OpenAPI con el que se generan los tipos TS."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.capacity_levels import CapacityLevel


class PointGeometry(BaseModel):
    type: Literal["Point"] = "Point"
    coordinates: tuple[float, float] = Field(description="[longitud, latitud] en WGS84")


class SubstationProperties(BaseModel):
    id: int
    code: str
    operator_code: str
    province: str | None
    municipality: str | None
    transport_node: str | None
    nodes: int = Field(description="Puntos de conexión con dato de capacidad")
    max_available_mw: float | None
    total_available_mw: float | None
    level: CapacityLevel
    regulatory_reserved: bool = Field(description="Algún punto con capacidad reservada")
    published_on: date | None = Field(description="Fecha de publicación del dato")
    source_url: str | None
    is_sample: bool


class SubstationFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: int
    geometry: PointGeometry
    properties: SubstationProperties


class SubstationCollection(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[SubstationFeature]


class CapacityPoint(BaseModel):
    published_on: date
    available_mw: float
    occupied_mw: float | None
    pending_mw: float | None


class NodeDetail(BaseModel):
    id: int
    code: str
    name: str | None
    voltage_kv: float
    regulatory_reserved: bool | None
    zero_star: bool | None
    scc_limited: bool | None
    comments: str | None
    history: list[CapacityPoint] = Field(description="Del dato más reciente al más antiguo")


class SubstationDetail(BaseModel):
    feature: SubstationFeature
    nodes: list[NodeDetail]


class ClassificationOut(BaseModel):
    status: Literal["ok", "failed"]
    category: str | None
    technology: str | None
    model_confidence: float | None = Field(description="Confianza declarada por el modelo")
    calibrated_confidence: float | None = Field(description="Null hasta calibrar")
    needs_review: bool
    summary: str | None
    entities: dict[str, object] | None
    provider: str
    model: str
    prompt_version: str
    created_at: datetime


class LocationOut(BaseModel):
    municipality: str
    province: str
    lon: float
    lat: float


class BulletinOut(BaseModel):
    id: int
    source: str
    external_id: str
    published_on: date
    section: str
    department: str
    title: str
    url: str
    is_sample: bool
    project_id: int | None
    classification: ClassificationOut | None
    capacity_mw: float | None = Field(
        description="Potencia que extrajo la IA, comprobada contra el texto del anuncio"
    )
    location: LocationOut | None = Field(
        description="Aproximada: centro del municipio que extrajo la IA"
    )


class BulletinPage(BaseModel):
    items: list[BulletinOut]
    total: int
    limit: int
    offset: int


class ProjectEventOut(BaseModel):
    bulletin_id: int
    source: str
    external_id: str
    published_on: date
    title: str
    url: str
    category: str
    summary: str | None
    needs_review: bool
    match_method: Literal["new", "case_number", "name"] = Field(
        description="Por qué se asignó a este proyecto"
    )


class ProjectOut(BaseModel):
    id: int
    name: str
    case_number: str | None = Field(description="Número de expediente")
    promoter: str | None
    technology: str | None
    capacity_mw: float | None = Field(description="La última potencia publicada")
    municipality: str | None
    province: str | None
    coordinates: tuple[float, float] | None = Field(
        description="[longitud, latitud] aproximada: centro del municipio"
    )
    stage: str = Field(description="Categoría de la última publicación")
    first_published_on: date
    last_published_on: date
    is_sample: bool
    events: list[ProjectEventOut] = Field(description="De la más reciente a la más antigua")


class ProjectPage(BaseModel):
    items: list[ProjectOut]
    total: int
    limit: int
    offset: int


class Stats(BaseModel):
    substations: int
    substations_with_capacity: int = Field(description="Con algún punto con capacidad > 0")
    nodes: int
    nodes_exhausted: int
    available_mw_total: float = Field(
        description="Suma orientativa: no es acumulable, los puntos comparten limitaciones de red"
    )
    capacity_published_on: date | None
    bulletins: int
    bulletins_last_30_days: int
    classified: int
    pending_review: int
    unclassified: int
    review_threshold: float


class RunOut(BaseModel):
    status: str
    target_date: date | None
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    items_found: int
    items_new: int
    error: str | None


class ScraperStatus(BaseModel):
    code: str
    name: str
    scraper_type: str
    status: str
    last_run: RunOut | None
    last_success_at: datetime | None
