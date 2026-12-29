from datetime import date

import pytest

from app.scrapers.base import StructureChangedError
from app.scrapers.capacity.ide import find_csv_links
from tests.conftest import read_fixture
from tests.ide_fakes import FakeIde


def test_finds_only_csv_links_by_icon() -> None:
    links = find_csv_links(read_fixture("ide/mapa_capacidad_recortado.html"))

    assert links == {
        date(2026, 12, 3): "https://www.i-de.es/documents/d/guest/2026_12_03_r1-001_generacion-1-",
        date(2026, 9, 4): "https://www.i-de.es/documents/d/guest/2026_09_04_r1-001_generacion-1-",
    }


def test_downloads_latest_csv_and_never_the_pdf() -> None:
    fake = FakeIde()
    scraper = fake.scraper()

    fetched = scraper.fetch(date(2026, 12, 28))
    records = scraper.normalize(fetched, scraper.parse(fetched))

    assert fetched.published_on == date(2026, 12, 3)
    assert len(records) == 12
    assert {r.published_on for r in records} == {date(2026, 12, 3)}
    assert records[0].node_code == "0012001072"
    assert not any(path.endswith("_generacion") for path in fake.requested)


def test_date_selects_the_file_in_force_then() -> None:
    fetched = FakeIde().scraper().fetch(date(2026, 10, 15))

    assert fetched.published_on == date(2026, 9, 4)


def test_before_first_publication_there_is_nothing() -> None:
    fetched = FakeIde().scraper().fetch(date(2026, 1, 1))

    assert fetched.payload is None


def test_csv_link_returning_something_else_is_a_structure_change() -> None:
    scraper = FakeIde(csv_headers={"content-type": "text/html"}).scraper()

    with pytest.raises(StructureChangedError, match="text/html"):
        scraper.fetch(date(2026, 12, 28))


def test_nodes_without_id_get_a_stable_ordinal_code() -> None:
    from dataclasses import replace

    scraper = FakeIde().scraper()
    fetched = scraper.fetch(date(2026, 12, 28))
    rows = [replace(row, node_id=None) for row in scraper.parse(fetched)]

    codes = [
        r.node_code for r in scraper.normalize(fetched, rows) if r.row.substation_code == "3017"
    ]

    assert codes == ["13.2kV#1", "30kV#1", "13.2kV#2", "30kV#2"]


def test_ignores_files_hosted_elsewhere() -> None:
    page = (
        '<a href="https://otro.example/documents/d/guest/2026_12_03_r1-001_generacion-1-">'
        '<img src="/csv.svg"></a>'
    )

    assert find_csv_links(page) == {}
