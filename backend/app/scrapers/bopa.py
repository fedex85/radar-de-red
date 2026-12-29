"""Scraper del Boletín Oficial del Principado de Asturias (BOPA).

- Sumario diario: página HTML. No hay API; los conjuntos de datos abiertos son anuales.
- Texto completo: PDF en www.asturias.es. La ficha HTML de cada disposición está prohibida en el
  robots.txt de miprincipado.asturias.es, así que no se usa.
"""

import logging
import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlencode

import httpx
from bs4 import BeautifulSoup, Tag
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
from app.scrapers.http import BlockedUrlError, PoliteClient
from app.scrapers.pdf import extract_pdf_text
from app.scrapers.repository import save_bulletins

logger = logging.getLogger(__name__)

SUMARIO_URL = "https://miprincipado.asturias.es/bopa-sumario"
PDF_URL = "https://www.asturias.es/bopa/{day:%Y/%m/%d}/{code}.pdf"

_MONTHS = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]
_HEADING_DATE = re.compile(r"Bolet[ií]n\b.*?(\d{1,2}) de ([a-z]+) de (\d{4})", re.IGNORECASE)
_CODE = re.compile(r"\[C[oó]d\.\s*(\d{4}-\d{4,6})\]")
_PAGE_FURNITURE = (
    re.compile(r"^https://(?:miprincipado|sede)\.asturias\.es/bopa$"),
    re.compile(r"^BOLETÍN OFICIAL DEL PRINCIPADO DE ASTURIAS$"),
    re.compile(r"^núm\. \d+ de \d{1,2}-[ivx]+-\d{4}(?: \d+/\d+)?$", re.IGNORECASE),
)


@dataclass(frozen=True)
class BopaItem:
    code: str
    published_on: date
    section: str  # "I. Principado de Asturias"
    epigraph: str | None  # "ANUNCIOS"
    department: str
    title: str


def summary_url(day: date) -> str:
    query = {
        "p_p_id": "pa_sede_bopa_web_portlet_SedeBopaSummaryWeb",
        "p_p_lifecycle": "0",
        "p_r_p_summaryDate": f"{day:%d/%m/%Y}",
        "p_r_p_summaryIsSearch": "false",
    }
    return f"{SUMARIO_URL}?{urlencode(query)}"


def _text(tag: Tag) -> str:
    return normalize_whitespace(tag.get_text(" "))


def heading_date(html: str) -> date:
    """Fecha del boletín que muestra la página, que no siempre es la que se pidió."""
    for heading in BeautifulSoup(html, "lxml").find_all("h1"):
        match = _HEADING_DATE.search(_text(heading))
        if match and match.group(2).lower() in _MONTHS:
            day, month, year = match.groups()
            return date(int(year), _MONTHS.index(month.lower()) + 1, int(day))
    raise StructureChangedError("El sumario no tiene un encabezado con la fecha del boletín")


class BopaScraper(Scraper[BopaItem, BulletinRecord]):
    code = "bopa"
    name = "Boletín Oficial del Principado de Asturias"
    base_url = "https://miprincipado.asturias.es/bopa"
    scraper_type = ScraperType.HTML

    def __init__(self, client: PoliteClient, *, energy_only: bool = True) -> None:
        self._client = client
        self._energy_only = energy_only

    def fetch(self, target_date: date) -> FetchResult:
        url = summary_url(target_date)
        response = self._client.get(url)
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ScraperError(f"El sumario respondió {response.status_code}") from exc
        # Los días sin boletín la web muestra, sin avisar, el último publicado.
        try:
            if heading_date(response.text) != target_date:
                return FetchResult(url=url, payload=None)
        except StructureChangedError:
            pass  # lo detecta parse(), con el HTML ya disponible para guardarlo en la ejecución
        return FetchResult(url=url, payload=response.text)

    def parse(self, fetched: FetchResult) -> list[BopaItem]:
        if fetched.payload is None:
            return []
        published_on = heading_date(fetched.payload)
        root = BeautifulSoup(fetched.payload, "lxml").find(id="bopa-boletin")
        if not isinstance(root, Tag):
            raise StructureChangedError("El sumario no tiene el bloque #bopa-boletin")

        # Los niveles son hermanos, no contenedores: cada título vale hasta el siguiente.
        section = epigraph = body = unit = ""
        items: list[BopaItem] = []
        for tag in root.find_all(["h4", "h5", "h6", "p", "dl"]):
            if tag.name == "h4":
                section, epigraph, body, unit = _text(tag), "", "", ""
            elif tag.name == "h5":
                epigraph, body, unit = _text(tag), "", ""
            elif tag.name == "h6":
                body, unit = _text(tag), ""
            elif tag.name == "p":
                unit = _text(tag)
            else:
                title = _text(tag.find("dt") or tag)
                code = _CODE.search(title)
                if code is None:
                    raise StructureChangedError(f"Disposición sin código: {title[:120]!r}")
                # En la administración local el órgano va partido: "AYUNTAMIENTOS" + "DE AVILÉS".
                owner = f"{epigraph} {body}" if body.startswith("DE ") else body
                parts = [part for part in ("Principado de Asturias", owner, unit) if part]
                items.append(
                    BopaItem(
                        code=code.group(1),
                        published_on=published_on,
                        section=section,
                        epigraph=epigraph or None,
                        department=". ".join(parts)[:255],
                        title=_CODE.sub("", title).strip(),
                    )
                )
        if not items:
            raise StructureChangedError("El sumario no contiene ninguna disposición")
        return items

    def normalize(self, fetched: FetchResult, items: list[BopaItem]) -> list[BulletinRecord]:
        records: list[BulletinRecord] = []
        for item in items:
            matches = energy_matches(item.title)
            if self._energy_only and not matches:
                continue
            logger.info("bopa.selected", extra={"external_id": item.code, "matches": matches})
            # La dirección se construye, no se toma de la página: solo se descarga de este sitio.
            url = PDF_URL.format(day=item.published_on, code=item.code)
            records.append(
                BulletinRecord(
                    external_id=f"BOPA-{item.code}",
                    published_on=item.published_on,
                    section=item.section.split(".")[0][:16],
                    department=item.department,
                    epigraph=item.epigraph,
                    title=item.title,
                    url=url,
                    url_pdf=url,
                    text=self._fetch_text(url),
                )
            )
        return records

    def save(
        self, session: Session, source: Source, records: list[BulletinRecord], run_id: int
    ) -> SaveStats:
        return save_bulletins(session, source, records, run_id)

    def _fetch_text(self, url: str) -> str | None:
        """Texto del PDF; si falla, la publicación se guarda sin texto y el worker lo reintenta."""
        try:
            response = self._client.get(url)
            response.raise_for_status()
            return extract_pdf_text(response.content, skip_lines=_PAGE_FURNITURE)
        except (httpx.HTTPError, BlockedUrlError, StructureChangedError) as exc:
            logger.warning("bopa.text_unavailable", extra={"url": url, "error": repr(exc)})
            return None
