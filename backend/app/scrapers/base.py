"""Interfaz común de los scrapers."""

import hashlib
import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import ClassVar

from app.models import ScraperType


class ScraperError(Exception):
    """Error de un scraper que debe quedar registrado en la ejecución."""


class StructureChangedError(ScraperError):
    """La respuesta no tiene la estructura esperada: probablemente la fuente ha cambiado."""


@dataclass(frozen=True)
class FetchResult:
    url: str
    payload: str | None  # None si la fuente no publicó nada para esa fecha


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

    @property
    def content_hash(self) -> str:
        return content_hash(self.title, self.text)


class Scraper[ItemT](ABC):
    code: ClassVar[str]
    name: ClassVar[str]
    base_url: ClassVar[str]
    scraper_type: ClassVar[ScraperType]

    @abstractmethod
    def fetch(self, target_date: date) -> FetchResult: ...

    @abstractmethod
    def parse(self, fetched: FetchResult) -> list[ItemT]: ...

    @abstractmethod
    def normalize(self, items: list[ItemT]) -> list[BulletinRecord]: ...


_WHITESPACE = re.compile(r"\s+")


def normalize_whitespace(value: str) -> str:
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFC", value)).strip()


def content_hash(title: str, text: str | None) -> str:
    """Hash del contenido normalizado (no del HTML, que cambia sin que cambie el texto)."""
    normalized = normalize_whitespace(title) + "\n" + normalize_whitespace(text or "")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
