"""Ejecuta un scraper, guarda lo extraído y registra la ejecución en `scraper_runs`."""

import logging
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.models import RunStatus, ScraperRun
from app.scrapers.base import FetchResult, Scraper, sha256
from app.scrapers.repository import ensure_source, save_bulletins

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 2000


@dataclass(frozen=True)
class RunSummary:
    run_id: int
    source_code: str
    target_date: date
    status: RunStatus
    items_found: int = 0
    items_new: int = 0
    items_updated: int = 0
    error: str | None = None


def run_scraper(
    scraper: Scraper[Any], session_factory: sessionmaker[Session], target_date: date
) -> RunSummary:
    """Nunca lanza excepciones por un fallo de la fuente: lo registra como `failed`."""
    started = time.monotonic()

    with session_factory() as session:
        source = ensure_source(session, scraper)
        run = ScraperRun(source_id=source.id, target_date=target_date)
        session.add(run)
        session.commit()
        run_id, source_id = run.id, source.id

    fetched: FetchResult | None = None
    with session_factory() as session:
        try:
            fetched = scraper.fetch(target_date)
            items = scraper.parse(fetched)
            records = scraper.normalize(items)
            source = ensure_source(session, scraper)
            stats = save_bulletins(session, source, records, run_id)
            status = RunStatus.SUCCESS if fetched.payload is not None else RunStatus.EMPTY
            summary = RunSummary(
                run_id=run_id,
                source_code=scraper.code,
                target_date=target_date,
                status=status,
                items_found=len(items),
                items_new=stats.new,
                items_updated=stats.updated,
            )
            _finish(session, run_id, summary, started, fetched)
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.exception(
                "scraper.failed", extra={"source": scraper.code, "date": target_date.isoformat()}
            )
            summary = RunSummary(
                run_id=run_id,
                source_code=scraper.code,
                target_date=target_date,
                status=RunStatus.FAILED,
                error=f"{type(exc).__name__}: {exc}"[:MAX_ERROR_LENGTH],
            )
            _finish(session, run_id, summary, started, fetched, keep_payload=True)
            session.commit()

    logger.info(
        "scraper.finished",
        extra={
            "source": scraper.code,
            "source_id": source_id,
            "date": target_date.isoformat(),
            "status": summary.status.value,
            "found": summary.items_found,
            "new": summary.items_new,
            "updated": summary.items_updated,
        },
    )
    return summary


def _finish(
    session: Session,
    run_id: int,
    summary: RunSummary,
    started: float,
    fetched: FetchResult | None,
    *,
    keep_payload: bool = False,
) -> None:
    run = session.get_one(ScraperRun, run_id)
    run.status = summary.status.value
    run.finished_at = datetime.now(UTC)
    run.duration_ms = int((time.monotonic() - started) * 1000)
    run.items_found = summary.items_found
    run.items_new = summary.items_new
    run.items_updated = summary.items_updated
    run.error = summary.error
    if fetched is not None and fetched.payload is not None:
        run.payload_hash = sha256(fetched.payload)
        if keep_payload:
            run.raw_payload = fetched.payload
