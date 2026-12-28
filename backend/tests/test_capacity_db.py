"""Capacidad de i-DE contra PostGIS real. Se ejecuta con RUN_INTEGRATION=1."""

from datetime import date

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.models import CapacitySnapshot, GridNode, RunStatus, Substation
from app.scrapers.runner import run_scraper
from tests.conftest import requires_db
from tests.ide_fakes import FakeIde

pytestmark = requires_db
TODAY = date(2026, 12, 28)


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_saves_substations_nodes_and_snapshots(session_factory: sessionmaker[Session]) -> None:
    summary = run_scraper(FakeIde().scraper(), session_factory, TODAY)

    assert summary.status is RunStatus.SUCCESS
    assert summary.items_found == 12
    assert summary.items_new == 12
    with session_factory() as session:
        assert count(session, Substation) == 8
        assert count(session, GridNode) == 12
        assert count(session, CapacitySnapshot) == 12


def test_utm_coordinates_are_converted_to_wgs84(session_factory: sessionmaker[Session]) -> None:
    run_scraper(FakeIde().scraper(), session_factory, TODAY)

    with session_factory() as session:
        lon, lat, srid = session.execute(
            text(
                "SELECT ST_X(location), ST_Y(location), ST_SRID(location) "
                "FROM substations WHERE code = '3844'"
            )
        ).one()
    # Subestación de Lada (Langreo, Asturias).
    assert srid == 4326
    assert -5.75 < lon < -5.65
    assert 43.27 < lat < 43.33


def test_same_file_twice_does_not_duplicate(session_factory: sessionmaker[Session]) -> None:
    run_scraper(FakeIde().scraper(), session_factory, TODAY)
    second = run_scraper(FakeIde().scraper(), session_factory, TODAY)

    assert second.items_new == 0
    with session_factory() as session:
        assert count(session, CapacitySnapshot) == 12


def test_older_publication_adds_history_without_new_nodes(
    session_factory: sessionmaker[Session],
) -> None:
    run_scraper(FakeIde().scraper(), session_factory, TODAY)
    older = run_scraper(FakeIde().scraper(), session_factory, date(2026, 10, 1))

    assert older.items_new == 12
    with session_factory() as session:
        assert count(session, GridNode) == 12
        dates = set(session.scalars(select(CapacitySnapshot.published_on)))
    assert dates == {date(2026, 9, 4), date(2026, 12, 3)}


def test_broken_csv_is_recorded_as_failed(session_factory: sessionmaker[Session]) -> None:
    summary = run_scraper(FakeIde(csv=b"columna;rara\n1;2\n").scraper(), session_factory, TODAY)

    assert summary.status is RunStatus.FAILED
    assert summary.error and "Cabecera distinta" in summary.error
    with session_factory() as session:
        assert count(session, Substation) == 0
