"""Capacidad de acceso de generación publicada por i-DE (Iberdrola, R1-001).

La página del mapa de capacidad enlaza el fichero de cada mes en PDF, CSV y XLSX. Se usa el
CSV (formato CNMC) y, con `--date`, el último publicado en esa fecha o antes (histórico).
"""

import re
from collections import defaultdict
from datetime import date
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup, Tag
from sqlalchemy.orm import Session

from app.models import ScraperType, Source
from app.scrapers.base import FetchResult, SaveStats, Scraper, ScraperError, StructureChangedError
from app.scrapers.capacity.cnmc_format import CapacityRow, decode, parse_generation_csv
from app.scrapers.capacity.repository import CapacityRecord, save_capacity
from app.scrapers.http import PoliteClient

SITE_URL = "https://www.i-de.es"
PAGE_URL = f"{SITE_URL}/conexion-red-electrica/produccion-energia/mapa-capacidad-acceso"
_FILE_LINK = re.compile(
    r"/documents/d/guest/(\d{4})_(\d{2})_(\d{2})_r1-001_generacion(?:-\d+-)?$", re.IGNORECASE
)


def find_csv_links(html: str, base_url: str = PAGE_URL) -> dict[date, str]:
    """Enlaces al CSV de cada publicación. El formato se reconoce por el icono del enlace."""
    soup = BeautifulSoup(html, "lxml")
    links: dict[date, str] = {}
    for anchor in soup.find_all("a", href=True):
        if not isinstance(anchor, Tag):
            continue
        href = str(anchor["href"])
        match = _FILE_LINK.search(href)
        if match is None:
            continue
        icon = anchor.find("img")
        icon_src = str(icon.get("src", "")) if isinstance(icon, Tag) else ""
        if "csv" not in icon_src.lower() and not href.lower().endswith(".csv"):
            continue
        url = urljoin(base_url, href)
        if not url.startswith(f"{SITE_URL}/"):  # solo se descarga de la propia web de i-DE
            continue
        year, month, day = (int(part) for part in match.groups())
        links.setdefault(date(year, month, day), url)
    return links


def _looks_like_csv(response: httpx.Response) -> bool:
    content_type = response.headers.get("content-type", "").lower()
    disposition = response.headers.get("content-disposition", "").lower()
    return "csv" in content_type or ".csv" in disposition


class IdeCapacityScraper(Scraper[CapacityRow, CapacityRecord]):
    code = "ide-capacidad-generacion"
    name = "i-DE · Capacidad de acceso de generación"
    base_url = SITE_URL
    scraper_type = ScraperType.FILE

    def __init__(self, client: PoliteClient) -> None:
        self._client = client

    def fetch(self, target_date: date) -> FetchResult:
        page = self._client.get(PAGE_URL)
        if page.status_code != 200:
            raise ScraperError(f"La página del mapa de capacidad respondió {page.status_code}")

        links = find_csv_links(page.text)
        if not links:
            raise StructureChangedError("No se encuentran enlaces al CSV en la página de i-DE")
        eligible = [published for published in links if published <= target_date]
        if not eligible:
            return FetchResult(url=PAGE_URL, payload=None)

        published_on = max(eligible)
        url = links[published_on]
        response = self._client.get(url)
        if response.status_code != 200:
            raise ScraperError(f"El CSV respondió {response.status_code}: {url}")
        if not _looks_like_csv(response):
            raise StructureChangedError(
                f"El enlace marcado como CSV devuelve {response.headers.get('content-type')}: {url}"
            )
        return FetchResult(url=url, payload=decode(response.content), published_on=published_on)

    def parse(self, fetched: FetchResult) -> list[CapacityRow]:
        if fetched.payload is None:
            return []
        return parse_generation_csv(fetched.payload)

    def normalize(self, fetched: FetchResult, items: list[CapacityRow]) -> list[CapacityRecord]:
        if not items:
            return []
        if fetched.published_on is None:
            raise ScraperError("Falta la fecha de publicación del fichero de capacidad")

        # Sin identificador de punto de conexión (columna extra opcional), se numera por orden
        # dentro de cada subestación y tensión. i-DE sí lo publica.
        ordinal: defaultdict[tuple[str, str], int] = defaultdict(int)
        records: list[CapacityRecord] = []
        for row in items:
            if row.node_id:
                node_code = row.node_id
            else:
                key = (row.substation_code, str(row.voltage_kv))
                ordinal[key] += 1
                node_code = f"{format(row.voltage_kv.normalize(), 'f')}kV#{ordinal[key]}"
            records.append(
                CapacityRecord(
                    row=row,
                    node_code=node_code,
                    published_on=fetched.published_on,
                    source_url=fetched.url,
                )
            )
        return records

    def save(
        self, session: Session, source: Source, records: list[CapacityRecord], run_id: int
    ) -> SaveStats:
        return save_capacity(session, records, run_id)
