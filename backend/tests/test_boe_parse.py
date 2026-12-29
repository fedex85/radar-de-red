from datetime import date

import pytest

from app.scrapers.base import BulletinRecord, FetchResult, StructureChangedError
from app.scrapers.boe import BoeScraper, extract_text
from tests.conftest import read_fixture

SUMARIO = read_fixture("boe/sumario_20261222_recortado.json")


def parse(payload: str | None) -> list:  # type: ignore[type-arg]
    scraper = BoeScraper(client=None)  # type: ignore[arg-type]  # parse no usa la red
    return scraper.parse(FetchResult(url="https://example.test", payload=payload))


def test_parses_every_item_of_the_summary() -> None:
    items = parse(SUMARIO)

    assert len(items) == 10
    assert {item.published_on for item in items} == {date(2026, 12, 22)}


def test_handles_single_item_objects_and_lists() -> None:
    by_id = {item.external_id: item for item in parse(SUMARIO)}

    # Un solo item como objeto (no lista) dentro del departamento.
    single = by_id["BOE-B-2026-42004"]
    assert single.section_code == "5B"
    assert single.department == "MINISTERIO DE POLÍTICA TERRITORIAL Y MEMORIA DEMOCRÁTICA"
    assert single.epigraph is None
    assert single.url_pdf == "https://www.boe.es/boe/dias/2026/12/22/pdfs/BOE-B-2026-42004.pdf"

    # Item dentro de un epígrafe.
    assert by_id["BOE-A-2026-26905"].epigraph == "Sistema eléctrico"


def test_no_publication_means_no_items() -> None:
    assert parse(None) == []


@pytest.mark.parametrize(
    "payload",
    ["no es json", '{"data": {}}', '{"data": {"sumario": {"metadatos": {}, "diario": []}}}'],
)
def test_unexpected_structure_raises(payload: str) -> None:
    with pytest.raises(StructureChangedError):
        parse(payload)


def test_extract_text_from_document_page() -> None:
    text = extract_text(read_fixture("boe/txt_BOE-B-2026-42004_recortado.html"))

    assert text.startswith("Con fecha 23 de junio de 2026")
    assert "a) Peticionario: Proyecto Núñez de Balboa, S.L." in text.splitlines()
    assert "Anuncio del Área" not in text  # el título (h3) no forma parte del texto


def test_extract_text_detects_layout_change() -> None:
    with pytest.raises(StructureChangedError):
        extract_text("<html><body><div id='otro'><p>Hola</p></div></body></html>")


def test_only_https_links_are_accepted() -> None:
    record = {
        "external_id": "X",
        "published_on": date(2026, 12, 22),
        "section": "1",
        "department": "D",
        "epigraph": None,
        "title": "T",
        "url_pdf": None,
        "text": None,
    }

    with pytest.raises(StructureChangedError, match="Enlace no válido"):
        BulletinRecord(url="javascript:alert(1)", **record)  # type: ignore[arg-type]
