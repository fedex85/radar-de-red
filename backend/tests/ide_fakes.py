"""i-DE simulado con las fixtures reales, para tests sin red."""

from pathlib import Path

import httpx

from app.scrapers.capacity.ide import IdeCapacityScraper
from app.scrapers.http import PoliteClient
from tests.conftest import FIXTURES, read_fixture

PAGE = read_fixture("ide/mapa_capacidad_recortado.html")
CSV = (Path(FIXTURES) / "ide/2026_12_03_R1-001_Generacion_recortado.csv").read_bytes()
CSV_HEADERS = {
    "content-type": "text/csv",
    "content-disposition": 'attachment; filename="2026_12_03_R1-001_Generacion.csv"',
}


class FakeIde:
    def __init__(self, *, csv: bytes = CSV, csv_headers: dict[str, str] | None = None) -> None:
        self.csv = csv
        self.csv_headers = csv_headers if csv_headers is not None else CSV_HEADERS
        self.requested: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requested.append(request.url.path)
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\nDisallow: /search?\n")
        if path == "/conexion-red-electrica/produccion-energia/mapa-capacidad-acceso":
            return httpx.Response(200, text=PAGE)
        if path.endswith("_r1-001_generacion-1-"):  # el enlace con icono CSV
            return httpx.Response(200, content=self.csv, headers=self.csv_headers)
        if path.endswith("_r1-001_generacion"):
            return httpx.Response(
                200, content=b"%PDF-1.4", headers={"content-type": "application/pdf"}
            )
        return httpx.Response(404)

    def scraper(self) -> IdeCapacityScraper:
        client = PoliteClient(
            user_agent="test",
            transport=httpx.MockTransport(self.handler),
            min_interval_s=0,
            max_retries=0,
            sleep=lambda _: None,
        )
        return IdeCapacityScraper(client)
