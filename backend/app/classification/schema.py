"""Contrato de la salida del LLM. Todo lo que no cumpla esto se rechaza y se reintenta."""

from pydantic import BaseModel, ConfigDict, Field

from app.classification.taxonomy import Category, Technology


class Entities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proyecto: str | None = Field(default=None, max_length=255)
    promotor: str | None = Field(default=None, max_length=255)
    potencia_mw: float | None = Field(default=None, ge=0, le=10_000)
    provincia: str | None = Field(default=None, max_length=100)
    municipios: list[str] = Field(default_factory=list, max_length=30)


class ClassificationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categoria: Category
    tecnologia: Technology
    confianza: float = Field(ge=0, le=1)
    resumen: str = Field(min_length=1, max_length=600)
    entidades: Entities
