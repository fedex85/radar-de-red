"""Scraper del Boletín Oficial del Estado (BOE).

- Sumario diario: API de datos abiertos (JSON).
- Texto completo: página HTML `txt.php`. La versión XML (`xml.php`) está prohibida en el
  robots.txt del BOE, así que no se usa.
"""

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.models import ScraperType, Source
from app.scrapers.base import (
    BulletinRecord,
    FetchResult,
    SaveStats,
    Scraper,
    ScraperError,
    StructureChangedError,
    normalize_whitespace,
)
from app.scrapers.filters import energy_matches
from app.scrapers.http import PoliteClient, RobotsDisallowedError
from app.scrapers.repository import save_bulletins

logger = logging.getLogger(__name__)

SUMARIO_URL = "https://www.boe.es/datosabiertos/api/boe/sumario/{day:%Y%m%d}"
TEXT_URL = "https://www.boe.es/diario_boe/txt.php?id={external_id}"


@dataclass(frozen=True)
class BoeItem:
    external_id: str
    published_on: date
    section_code: str
    section_name: str
    department: str
    epigraph: str | None
    title: str
    url_html: str
    url_pdf: str | None


def _as_list(value: Any) -> list[Any]:
    """La API devuelve un objeto cuando hay un solo elemento y una lista cuando hay varios."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def extract_text(html: str) -> str:
    """Texto del documento de una página `txt.php` del BOE."""
    soup = BeautifulSoup(html, "lxml")
    container = soup.select_one("#textoxslt")
    if container is None:
        raise StructureChangedError("No se encuentra #textoxslt en la página del documento")
    blocks = [normalize_whitespace(node.get_text(" ")) for node in container.find_all(["p", "li"])]
    text = "\n".join(block for block in blocks if block)
    if not text:
        raise StructureChangedError("El documento no contiene párrafos")
    return text


class BoeScraper(Scraper[BoeItem, BulletinRecord]):
    code = "boe"
    name = "Boletín Oficial del Estado"
    base_url = "https://www.boe.es"
    scraper_type = ScraperType.API

    def __init__(self, client: PoliteClient, *, energy_only: bool = True) -> None:
        self._client = client
        self._energy_only = energy_only

    def fetch(self, target_date: date) -> FetchResult:
        url = SUMARIO_URL.format(day=target_date)
        response = self._client.get(url, headers={"Accept": "application/json"})
        if response.status_code == 404:
            # Domingos y días sin BOE: la API responde 404 (y en XML aunque pidamos JSON).
            return FetchResult(url=url, payload=None)
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ScraperError(f"El sumario respondió {response.status_code}") from exc
        return FetchResult(url=url, payload=response.text)

    def parse(self, fetched: FetchResult) -> list[BoeItem]:
        if fetched.payload is None:
            return []
        try:
            document = json.loads(fetched.payload)
            sumario = document["data"]["sumario"]
            published_on = datetime.strptime(
                sumario["metadatos"]["fecha_publicacion"], "%Y%m%d"
            ).date()
            return [
                item
                for diario in _as_list(sumario["diario"])
                for item in self._parse_diario(diario, published_on)
            ]
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise StructureChangedError(f"Sumario con estructura inesperada: {exc!r}") from exc

    def _parse_diario(self, diario: dict[str, Any], published_on: date) -> list[BoeItem]:
        items: list[BoeItem] = []
        for seccion in _as_list(diario.get("seccion")):
            for departamento in _as_list(seccion.get("departamento")):
                groups: list[tuple[str | None, Any]] = [(None, departamento.get("item"))]
                groups += [
                    (epigrafe["nombre"], epigrafe.get("item"))
                    for epigrafe in _as_list(departamento.get("epigrafe"))
                ]
                for epigraph, raw_items in groups:
                    for raw in _as_list(raw_items):
                        url_pdf = raw.get("url_pdf")
                        items.append(
                            BoeItem(
                                external_id=raw["identificador"],
                                published_on=published_on,
                                section_code=seccion["codigo"],
                                section_name=seccion["nombre"],
                                department=departamento["nombre"],
                                epigraph=epigraph,
                                title=normalize_whitespace(raw["titulo"]),
                                url_html=raw["url_html"],
                                url_pdf=url_pdf.get("texto") if isinstance(url_pdf, dict) else None,
                            )
                        )
        return items

    def normalize(self, fetched: FetchResult, items: list[BoeItem]) -> list[BulletinRecord]:
        records: list[BulletinRecord] = []
        for item in items:
            matches = energy_matches(item.title)
            if self._energy_only and not matches:
                continue
            logger.info("boe.selected", extra={"external_id": item.external_id, "matches": matches})
            records.append(
                BulletinRecord(
                    external_id=item.external_id,
                    published_on=item.published_on,
                    section=item.section_code,
                    department=item.department,
                    epigraph=item.epigraph,
                    title=item.title,
                    url=item.url_html,
                    url_pdf=item.url_pdf,
                    text=self._fetch_text(item.external_id),
                )
            )
        return records

    def save(
        self, session: Session, source: Source, records: list[BulletinRecord], run_id: int
    ) -> SaveStats:
        return save_bulletins(session, source, records, run_id)

    def _fetch_text(self, external_id: str) -> str | None:
        """Texto completo; si falla, se guarda la publicación sin texto y se reintenta otro día."""
        url = TEXT_URL.format(external_id=external_id)
        try:
            response = self._client.get(url)
            response.raise_for_status()
            return extract_text(response.text)
        except (httpx.HTTPError, RobotsDisallowedError, StructureChangedError) as exc:
            logger.warning(
                "boe.text_unavailable", extra={"external_id": external_id, "error": repr(exc)}
            )
            return None
