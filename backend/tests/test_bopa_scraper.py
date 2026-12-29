from datetime import date

import pytest

from app.scrapers.base import FetchResult, StructureChangedError
from app.scrapers.pdf import extract_pdf_text
from tests.bopa_fakes import ENERGY_CODES, PDF, SUMARIO, FakeBopa, make_pdf

DAY = date(2026, 12, 17)


def test_parses_sections_and_departments() -> None:
    scraper = FakeBopa().scraper()

    items = {item.code: item for item in scraper.parse(scraper.fetch(DAY))}

    assert len(items) == 6
    line = items["2026-10086"]
    assert line.published_on == DAY
    assert line.section == "I. Principado de Asturias"
    assert line.epigraph == "OTRAS DISPOSICIONES"
    assert line.department == ("Principado de Asturias. CONSEJERÍA DE CIENCIA, INDUSTRIA Y EMPLEO")
    assert line.title.endswith("alta tensión. Expte. AUTO/2026/80955 (AT-13015).")
    assert items["2026-10116"].department == "Principado de Asturias. AYUNTAMIENTOS DE AVILÉS"


def test_keeps_energy_and_reads_the_allowed_pdf() -> None:
    fake = FakeBopa()
    scraper = fake.scraper()
    fetched = scraper.fetch(DAY)

    records = scraper.normalize(fetched, scraper.parse(fetched))

    assert {record.external_id for record in records} == ENERGY_CODES
    assert all(r.text and r.text.startswith("Primero.—Autorizar la instalación") for r in records)
    assert records[0].url == "https://www.asturias.es/bopa/2026/12/17/2026-10086.pdf"
    assert not any("/bopa/disposiciones" in url for url in fake.requested)


def test_day_without_bulletin_is_empty_even_if_the_site_shows_the_last_one() -> None:
    scraper = FakeBopa().scraper()

    fetched = scraper.fetch(date(2026, 12, 19))  # sábado: la web devuelve el del 17

    assert fetched.payload is None
    assert scraper.parse(fetched) == []


def test_damaged_pdf_keeps_the_publication_without_text() -> None:
    scraper = FakeBopa(pdf=b"<html>mantenimiento</html>").scraper()
    fetched = scraper.fetch(DAY)

    records = scraper.normalize(fetched, scraper.parse(fetched))

    assert len(records) == len(ENERGY_CODES)
    assert {record.text for record in records} == {None}


@pytest.mark.parametrize(
    "html",
    [
        "<h1>Mantenimiento</h1>",
        SUMARIO.replace("bopa-boletin", "otro"),
        SUMARIO.replace("[Cód.", "[Ref."),
        '<h1>Boletín Nº 1 del jueves 17 de diciembre de 2026</h1><div id="bopa-boletin"></div>',
    ],
)
def test_layout_changes_are_reported_with_the_page(html: str) -> None:
    scraper = FakeBopa(html).scraper()
    fetched = scraper.fetch(DAY)

    assert fetched.payload == html  # se guarda para poder diagnosticarlo
    with pytest.raises(StructureChangedError):
        scraper.parse(FetchResult(url=fetched.url, payload=html))


def test_pdf_text_without_rotated_margin() -> None:
    assert "2026-10086" not in extract_pdf_text(PDF)
    with pytest.raises(StructureChangedError):
        extract_pdf_text(make_pdf([]))
