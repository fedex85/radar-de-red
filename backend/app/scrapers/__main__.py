"""Lanza un scraper a mano.

python -m app.scrapers boe                       # hoy
python -m app.scrapers boe --date 2026-12-22
python -m app.scrapers boe --from 2026-12-01 --to 2026-12-22
"""

import argparse
import sys
from datetime import date, timedelta

from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db import get_engine
from app.logging_config import configure_logging
from app.models import RunStatus
from app.scrapers.boe import BoeScraper
from app.scrapers.http import PoliteClient
from app.scrapers.runner import run_scraper


def _dates(args: argparse.Namespace) -> list[date]:
    if args.date_from:
        end = args.date_to or date.today()
        return [args.date_from + timedelta(days=n) for n in range((end - args.date_from).days + 1)]
    return [args.date or date.today()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.scrapers")
    parser.add_argument("source", choices=["boe"])
    parser.add_argument("--date", type=date.fromisoformat)
    parser.add_argument("--from", dest="date_from", type=date.fromisoformat)
    parser.add_argument("--to", dest="date_to", type=date.fromisoformat)
    parser.add_argument("--all", action="store_true", help="guardar también lo que no es energía")
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False)

    failed = False
    with PoliteClient(
        user_agent=settings.scraper_user_agent,
        timeout_s=settings.scraper_timeout_s,
        max_retries=settings.scraper_max_retries,
        min_interval_s=settings.scraper_min_interval_s,
    ) as client:
        scraper = BoeScraper(client, energy_only=not args.all)
        for day in _dates(args):
            summary = run_scraper(scraper, session_factory, day)
            print(
                f"{day} {summary.status.value:8} encontradas={summary.items_found} "
                f"nuevas={summary.items_new} actualizadas={summary.items_updated}"
                + (f" error={summary.error}" if summary.error else "")
            )
            failed |= summary.status is RunStatus.FAILED
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
