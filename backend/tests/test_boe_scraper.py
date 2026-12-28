from datetime import date

from tests.boe_fakes import ENERGY_IDS, FakeBoe


def test_keeps_only_energy_publications_with_their_text() -> None:
    fake = FakeBoe()
    scraper = fake.scraper()

    fetched = scraper.fetch(date(2026, 12, 22))
    records = scraper.normalize(fetched, scraper.parse(fetched))

    assert {record.external_id for record in records} == ENERGY_IDS
    assert all(record.text and record.text.startswith("Con fecha") for record in records)
    # Solo se descarga el texto de lo que pasa el filtro, y nunca por xml.php.
    assert sum("txt.php" in url for url in fake.requested) == len(ENERGY_IDS)
    assert not any("xml.php" in url for url in fake.requested)


def test_document_failure_keeps_the_publication_without_text() -> None:
    fake = FakeBoe(failing_docs=frozenset({"BOE-B-2026-42035"}))
    scraper = fake.scraper()

    fetched = scraper.fetch(date(2026, 12, 22))
    records = scraper.normalize(fetched, scraper.parse(fetched))
    by_id = {record.external_id: record for record in records}

    assert by_id["BOE-B-2026-42035"].text is None
    assert by_id["BOE-B-2026-42004"].text is not None


def test_sunday_without_boe_returns_no_payload() -> None:
    scraper = FakeBoe().scraper()

    fetched = scraper.fetch(date(2026, 12, 27))

    assert fetched.payload is None
    assert scraper.parse(fetched) == []


def test_content_hash_ignores_whitespace_changes() -> None:
    from app.scrapers.base import content_hash

    assert content_hash("Título  ", "uno\n  dos") == content_hash("Título", "uno dos")
    assert content_hash("Título", "uno") != content_hash("Título", "dos")
