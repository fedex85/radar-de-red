"""Runner + base de datos real (PostGIS). Se ejecuta con RUN_INTEGRATION=1."""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Bulletin, RunStatus, ScraperRun, Source
from app.scrapers.runner import run_scraper
from tests.boe_fakes import ENERGY_IDS, FakeBoe
from tests.conftest import requires_db

pytestmark = requires_db
DAY = date(2026, 12, 22)


def test_saves_energy_bulletins_and_records_the_run(
    session_factory: sessionmaker[Session],
) -> None:
    summary = run_scraper(FakeBoe().scraper(), session_factory, DAY)

    assert summary.status is RunStatus.SUCCESS
    assert summary.items_found == 10
    assert summary.items_new == len(ENERGY_IDS)
    with session_factory() as session:
        ids = set(session.scalars(select(Bulletin.external_id)))
        run = session.get_one(ScraperRun, summary.run_id)
        source = session.scalars(select(Source)).one()
    assert ids == ENERGY_IDS
    assert source.code == "boe"
    assert run.status == "success"
    assert run.payload_hash and len(run.payload_hash) == 64
    assert run.raw_payload is None  # solo se guarda cuando falla
    assert run.duration_ms is not None


def test_running_twice_does_not_duplicate(session_factory: sessionmaker[Session]) -> None:
    run_scraper(FakeBoe().scraper(), session_factory, DAY)
    second = run_scraper(FakeBoe().scraper(), session_factory, DAY)

    assert second.items_new == 0
    assert second.items_updated == 0
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Bulletin)) == len(ENERGY_IDS)


def test_missing_text_is_filled_on_a_later_run(session_factory: sessionmaker[Session]) -> None:
    run_scraper(
        FakeBoe(failing_docs=frozenset({"BOE-B-2026-42035"})).scraper(), session_factory, DAY
    )
    later = run_scraper(FakeBoe().scraper(), session_factory, DAY)

    assert later.items_updated == 1
    with session_factory() as session:
        bulletin = session.scalars(
            select(Bulletin).where(Bulletin.external_id == "BOE-B-2026-42035")
        ).one()
    assert bulletin.text is not None


def test_structure_change_is_recorded_as_failed_with_payload(
    session_factory: sessionmaker[Session],
) -> None:
    broken = '{"data": {"sumario_nuevo": {}}}'

    summary = run_scraper(FakeBoe(sumario=broken).scraper(), session_factory, DAY)

    assert summary.status is RunStatus.FAILED
    assert summary.error and "StructureChangedError" in summary.error
    with session_factory() as session:
        run = session.get_one(ScraperRun, summary.run_id)
        assert run.status == "failed"
        assert run.raw_payload == broken
        assert session.scalar(select(func.count()).select_from(Bulletin)) == 0


def test_day_without_boe_is_empty_not_failed(session_factory: sessionmaker[Session]) -> None:
    summary = run_scraper(FakeBoe().scraper(), session_factory, date(2026, 12, 27))

    assert summary.status is RunStatus.EMPTY
