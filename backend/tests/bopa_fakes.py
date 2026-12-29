"""BOPA simulado: sumario real recortado y PDF mínimos generados aquí."""

import httpx

from app.scrapers.bopa import BopaScraper
from app.scrapers.http import PoliteClient
from tests.conftest import read_fixture

SUMARIO = read_fixture("bopa/sumario_20261217_recortado.html")
ENERGY_CODES = {"BOPA-2026-10086", "BOPA-2026-10190", "BOPA-2026-10200", "BOPA-2026-10144"}
# Extracto de reglas reales: con línea en blanco tras User-Agent y con comodines.
ROBOTS_SEDE = """User-Agent: *

Allow: /buscador$
Disallow: /buscador?
Disallow: *.pdf$
Disallow: /bopa/disposiciones?p_p_id=pa_sede_bopa_web_portlet_SedeBopaDispositionWeb*
"""
ROBOTS_WWW = "User-agent: *\nDisallow:\nDisallow: */bopa/2011/05/23/2011-10276.pdf\n"


def make_pdf(lines: list[str], *, margin: str = "Cód. 2026-10086") -> bytes:
    """PDF de una página con las líneas indicadas y un texto girado 90° en el margen."""

    def text(value: str) -> str:
        raw = value.encode("cp1252").decode("latin-1")
        return raw.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")

    body = [f"1 0 0 1 60 {780 - 16 * n} Tm ({text(line)}) Tj" for n, line in enumerate(lines)]
    body.append(f"0 1 -1 0 30 400 Tm ({text(margin)}) Tj")
    stream = "BT /F1 10 Tf " + "\n".join(body) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    output = b"%PDF-1.4\n"
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n{content}\nendobj\n".encode("latin-1")
    xref = len(output)
    output += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    output += b"".join(f"{offset:010} 00000 n \n".encode() for offset in offsets)
    output += (
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    ).encode()
    return output


PDF = make_pdf(
    [
        "https://miprincipado.asturias.es/bopa",
        "BOLETÍN OFICIAL DEL PRINCIPADO DE ASTURIAS",
        "núm. 242 de 17-xii-2026 1/2",
        "Primero.—Autorizar la insta-",
        "lación eléctrica en Santianes, concejo de Sariego.",
    ]
)


class FakeBopa:
    def __init__(self, sumario: str = SUMARIO, *, pdf: bytes = PDF) -> None:
        self.sumario = sumario
        self.pdf = pdf
        self.requested: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        self.requested.append(str(url))
        if url.path == "/robots.txt":
            sede = url.host == "miprincipado.asturias.es"
            return httpx.Response(200, text=ROBOTS_SEDE if sede else ROBOTS_WWW)
        if url.path == "/bopa-sumario":
            return httpx.Response(200, text=self.sumario)  # también los días sin boletín
        if url.host == "www.asturias.es" and url.path.endswith(".pdf"):
            return httpx.Response(200, content=self.pdf)
        return httpx.Response(404)

    def scraper(self) -> BopaScraper:
        return BopaScraper(
            PoliteClient(
                user_agent="test",
                transport=httpx.MockTransport(self.handler),
                min_interval_s=0,
                max_retries=0,
                sleep=lambda _: None,
            )
        )
