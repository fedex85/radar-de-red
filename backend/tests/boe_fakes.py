"""BOE simulado con las fixtures reales, para tests sin red."""

import httpx

from app.scrapers.boe import BoeScraper
from app.scrapers.http import PoliteClient
from tests.conftest import read_fixture

SUMARIO = read_fixture("boe/sumario_20261222_recortado.json")
DOCUMENT = read_fixture("boe/txt_BOE-B-2026-42004_recortado.html")
ROBOTS = "User-agent: *\nDisallow: /diario_boe/xml.php?\n"

ENERGY_IDS = {
    "BOE-A-2026-26904",
    "BOE-A-2026-26905",
    "BOE-B-2026-42004",
    "BOE-B-2026-42035",
    "BOE-B-2026-42046",
}


class FakeBoe:
    def __init__(self, sumario: str = SUMARIO, *, failing_docs: frozenset[str] = frozenset()):
        self.sumario = sumario
        self.failing_docs = failing_docs
        self.requested: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requested.append(str(request.url))
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        if path == "/datosabiertos/api/boe/sumario/20261222":
            return httpx.Response(200, text=self.sumario)
        if path.startswith("/datosabiertos/api/boe/sumario/"):
            return httpx.Response(
                404, text="<response><status><code>404</code></status></response>"
            )
        if path == "/diario_boe/txt.php":
            doc_id = request.url.params["id"]
            if doc_id in self.failing_docs:
                return httpx.Response(500)
            return httpx.Response(200, text=DOCUMENT)
        return httpx.Response(404)

    def scraper(self) -> BoeScraper:
        client = PoliteClient(
            user_agent="test",
            transport=httpx.MockTransport(self.handler),
            min_interval_s=0,
            max_retries=0,
            sleep=lambda _: None,
        )
        return BoeScraper(client)
