"""Worker contra PostGIS real, sin red. Se ejecuta con RUN_INTEGRATION=1."""

from datetime import UTC, date, datetime

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.models import Bulletin, CapacitySnapshot, RunStatus, ScraperRun, Source
from app.scrapers.http import PoliteClient
from app.worker import Worker, build_scheduler, missing_days
from tests.boe_fakes import ENERGY_IDS, FakeBoe
from tests.bopa_fakes import FakeBopa
from tests.conftest import requires_db
from tests.ide_fakes import FakeIde

TODAY = date(2026, 12, 22)


def settings(lookback: int = 2) -> Settings:
    return Settings(_env_file=None, worker_lookback_days=lookback, groq_api_key=None)


def make_worker(
    sessions: sessionmaker[Session], boe_down: bool = False, lookback: int = 2
) -> Worker:
    boe, bopa, ide = FakeBoe(), FakeBopa(), FakeIde()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.boe.es":
            return httpx.Response(500) if boe_down else boe.handler(request)
        if request.url.host.endswith("asturias.es"):
            return bopa.handler(request)
        return ide.handler(request)

    def client(_: Settings) -> PoliteClient:
        return PoliteClient(
            user_agent="test",
            transport=httpx.MockTransport(handler),
            min_interval_s=0,
            max_retries=0,
            sleep=lambda _: None,
        )

    return Worker(settings(lookback), sessions, client_factory=client, today=lambda: TODAY)


@requires_db
def test_once_updates_everything_and_skips_done_days(
    session_factory: sessionmaker[Session],
) -> None:
    worker = make_worker(session_factory)

    assert worker.run_once()
    worker.update_bulletins()

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Bulletin)) == len(ENERGY_IDS)
        assert session.scalar(select(func.count()).select_from(CapacitySnapshot)) == 12
        boe_runs = session.scalars(
            select(ScraperRun.target_date).join(Source).where(Source.code == "boe")
        ).all()
    assert sorted(d for d in boe_runs if d) == [
        date(2026, 12, 20),
        date(2026, 12, 21),
        date(2026, 12, 22),
    ]


@requires_db
def test_boe_down_stops_early_and_capacity_still_runs(
    session_factory: sessionmaker[Session],
) -> None:
    make_worker(session_factory, boe_down=True, lookback=10).run_once()

    with session_factory() as session:
        failed = session.scalar(
            select(func.count())
            .select_from(ScraperRun)
            .where(ScraperRun.status == RunStatus.FAILED.value)
        )
        assert failed == 2
        assert session.scalar(select(func.count()).select_from(CapacitySnapshot)) == 12


@requires_db
def test_empty_today_is_checked_again(session_factory: sessionmaker[Session]) -> None:
    morning = datetime(2026, 12, 22, 5, tzinfo=UTC)
    with session_factory() as session:
        source = Source(code="boe", name="BOE", base_url="x", scraper_type="api")
        session.add(source)
        session.flush()
        for day in (date(2026, 12, 21), date(2026, 12, 22)):
            session.add(
                ScraperRun(source_id=source.id, target_date=day, status="empty", started_at=morning)
            )
        session.commit()

        assert missing_days(session, "boe", TODAY, 1) == [date(2026, 12, 22)]


def test_scheduler_runs_each_job_at_start_and_by_cron() -> None:
    scheduler = build_scheduler(Worker(settings(), sessionmaker()))

    assert {job.id for job in scheduler.get_jobs()} == {"bulletins", "capacity"}
