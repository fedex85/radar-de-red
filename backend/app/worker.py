"""Proceso que mantiene los datos al día: boletines, clasificación y capacidad de red.

python -m app.worker          # se queda en marcha y ejecuta cada tarea a su hora
python -m app.worker --once   # una pasada completa y termina
"""

import argparse
import logging
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.classification.service import ConfigError, build_client, classify_pending
from app.clock import TIMEZONE, today
from app.config import Settings, get_settings
from app.db import get_engine
from app.digest.service import send as send_digest
from app.logging_config import configure_logging
from app.models import Bulletin, RunStatus, ScraperRun, Source
from app.projects.service import run as link_projects
from app.scrapers.boe import BoeScraper
from app.scrapers.bopa import BopaScraper
from app.scrapers.capacity.ide import IdeCapacityScraper
from app.scrapers.http import PoliteClient
from app.scrapers.runner import run_scraper

logger = logging.getLogger(__name__)
MAX_CONSECUTIVE_FAILURES = 2
BULLETIN_SCRAPERS: tuple[type[BoeScraper] | type[BopaScraper], ...] = (BoeScraper, BopaScraper)


def missing_days(session: Session, source_code: str, until: date, lookback: int) -> list[date]:
    """Días sin una ejecución válida, de más antiguo a más reciente.

    "empty" solo cuenta si se comprobó un día posterior: un 404 de hoy puede ser que el
    boletín aún no se haya publicado. También cuentan los días con alguna publicación sin texto,
    porque falló su descarga.
    """
    first = until - timedelta(days=lookback)
    rows = session.execute(
        select(ScraperRun.target_date, ScraperRun.status, ScraperRun.started_at)
        .join(Source)
        .where(Source.code == source_code, ScraperRun.target_date >= first)
    )
    done = {
        target
        for target, status, started_at in rows
        if target is not None
        and (
            status == RunStatus.SUCCESS.value
            or (status == RunStatus.EMPTY.value and started_at.astimezone(TIMEZONE).date() > target)
        )
    }
    done -= set(
        session.scalars(
            select(Bulletin.published_on)
            .join(Source)
            .where(
                Source.code == source_code,
                Bulletin.published_on >= first,
                Bulletin.text.is_(None),
            )
        )
    )
    days = (first + timedelta(days=n) for n in range(lookback + 1))
    return [day for day in days if day not in done]


def http_client(settings: Settings) -> PoliteClient:
    return PoliteClient(
        user_agent=settings.scraper_user_agent,
        timeout_s=settings.scraper_timeout_s,
        max_retries=settings.scraper_max_retries,
        min_interval_s=settings.scraper_min_interval_s,
    )


class Worker:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker[Session],
        *,
        client_factory: Callable[[Settings], PoliteClient] = http_client,
        today: Callable[[], date] = today,
    ) -> None:
        self.settings = settings
        self._sessions = session_factory
        self._client_factory = client_factory
        self._today = today

    def update_bulletins(self) -> None:
        """Recupera los días que falten, clasifica lo nuevo y lo agrupa por proyecto."""
        with self._client_factory(self.settings) as client:
            for scraper_type in BULLETIN_SCRAPERS:
                self._catch_up(scraper_type(client))
        self.classify()
        link_projects(self._sessions)

    def _catch_up(self, scraper: BoeScraper | BopaScraper) -> None:
        with self._sessions() as session:
            days = missing_days(
                session, scraper.code, self._today(), self.settings.worker_lookback_days
            )
        failures = 0
        for day in days:
            summary = run_scraper(scraper, self._sessions, day)
            failures = failures + 1 if summary.status is RunStatus.FAILED else 0
            if failures >= MAX_CONSECUTIVE_FAILURES:
                # Si la fuente está caída no insistimos con el resto de días.
                logger.warning("worker.source_unavailable", extra={"source": scraper.code})
                break

    def classify(self) -> None:
        try:
            llm = build_client(self.settings)
        except ConfigError as exc:
            logger.warning("worker.classification_skipped", extra={"reason": str(exc)})
            return
        summary = classify_pending(
            self._sessions, llm, self.settings, limit=self.settings.worker_classify_limit
        )
        logger.info(
            "worker.classified",
            extra={
                "ok": summary.ok,
                "to_review": summary.to_review,
                "failed": summary.failed,
                "remaining": summary.remaining,
            },
        )

    def update_capacity(self) -> None:
        with self._client_factory(self.settings) as client:
            run_scraper(IdeCapacityScraper(client), self._sessions, self._today())

    def send_digest(self) -> None:
        send_digest(self._sessions, self.settings)

    def jobs(self) -> list[tuple[str, Callable[[], None], str]]:
        return [
            ("bulletins", self.update_bulletins, self.settings.worker_bulletins_cron),
            ("capacity", self.update_capacity, self.settings.worker_capacity_cron),
        ]

    def run_once(self) -> bool:
        """Una pasada de todas las tareas. El fallo de una no impide las demás."""
        ok = True
        for name, job, _ in self.jobs():
            try:
                job()
            except Exception:
                logger.exception("worker.job_failed", extra={"job": name})
                ok = False
        return ok


def build_scheduler(worker: Worker) -> BlockingScheduler:
    # Un solo hilo: las tareas nunca se solapan y se respeta el ritmo con cada web.
    scheduler = BlockingScheduler(
        timezone=TIMEZONE,
        executors={"default": ThreadPoolExecutor(1)},
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 3600},
    )
    for name, job, cron in worker.jobs():
        # Primera pasada al arrancar, para recuperar lo perdido mientras estuvo parado.
        scheduler.add_job(
            job,
            CronTrigger.from_crontab(cron, timezone=TIMEZONE),
            id=name,
            next_run_time=datetime.now(UTC),
        )
    if worker.settings.digest_enabled:
        # Solo a su hora: reiniciar el worker no debe mandar correos.
        scheduler.add_job(
            worker.send_digest,
            CronTrigger.from_crontab(worker.settings.worker_digest_cron, timezone=TIMEZONE),
            id="digest",
        )
    return scheduler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.worker")
    parser.add_argument("--once", action="store_true", help="una pasada y termina")
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    worker = Worker(settings, sessionmaker(bind=get_engine(), expire_on_commit=False))
    if args.once:
        return 0 if worker.run_once() else 1
    logger.info("worker.started", extra={"jobs": [name for name, _, _ in worker.jobs()]})
    try:
        build_scheduler(worker).start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("worker.stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
