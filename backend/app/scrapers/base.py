"""Interfaz común de los scrapers."""

import hashlib
import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import ClassVar

from sqlalchemy.orm import Session

from app.models import ScraperType, Source


class ScraperError(Exception):
    """Error de un scraper que debe quedar registrado en la ejecución."""


class StructureChangedError(ScraperError):
    """La respuesta no tiene la estructura esperada: probablemente la fuente ha cambiado."""


@dataclass(frozen=True)
class FetchResult:
    url: str
    payload: str | None  # None si la fuente no publicó nada para esa fecha
    published_on: date | None = None  # fecha del dato, si la fuente la da aparte


@dataclass(frozen=True)
class SaveStats:
    new: int
    updated: int
    unchanged: int


@dataclass(frozen=True)
class BulletinRecord:
    """Publicación ya normalizada, lista para guardar."""

    external_id: str
    published_on: date
    section: str
    department: str
    epigraph: str | None
    title: str
    url: str
    url_pdf: str | None
    text: str | None

    def __post_init__(self) -> None:
        # El panel enlaza a esta dirección: un "javascript:" sería una inyección en el navegador.
        if not self.url.startswith("https://"):
            raise StructureChangedError(f"Enlace no válido en {self.external_id}: {self.url!r}")

    @property
    def content_hash(self) -> str:
        return content_hash(self.title, self.text)


class Scraper[ItemT, RecordT](ABC):
    """fetch → parse → normalize → save. El runner orquesta y registra la ejecución."""

    code: ClassVar[str]
    name: ClassVar[str]
    base_url: ClassVar[str]
    scraper_type: ClassVar[ScraperType]

    @abstractmethod
    def fetch(self, target_date: date) -> FetchResult: ...

    @abstractmethod
    def parse(self, fetched: FetchResult) -> list[ItemT]: ...

    @abstractmethod
    def normalize(self, fetched: FetchResult, items: list[ItemT]) -> list[RecordT]: ...

    @abstractmethod
    def save(
        self, session: Session, source: Source, records: list[RecordT], run_id: int
    ) -> SaveStats: ...


_WHITESPACE = re.compile(r"\s+")


def normalize_whitespace(value: str) -> str:
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFC", value)).strip()


def content_hash(title: str, text: str | None) -> str:
    """Hash del contenido normalizado (no del HTML, que cambia sin que cambie el texto)."""
    normalized = normalize_whitespace(title) + "\n" + normalize_whitespace(text or "")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
