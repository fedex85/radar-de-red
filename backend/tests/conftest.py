import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"

requires_db = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1", reason="RUN_INTEGRATION != 1 (necesita PostGIS)"
)


def read_fixture(relative: str) -> str:
    return (FIXTURES / relative).read_text(encoding="utf-8")


def alembic_config() -> Config:
    return Config(str(BACKEND_DIR / "alembic.ini"))


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    """Base de datos migrada a la última versión (usa DATABASE_URL)."""
    command.upgrade(alembic_config(), "head")
    engine = create_engine(os.environ["DATABASE_URL"])
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(db_engine: Engine) -> Iterator[sessionmaker[Session]]:
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE digests, project_events, projects, classifications, capacity_snapshots, "
                "grid_nodes, substations, bulletins, scraper_runs, sources RESTART IDENTITY CASCADE"
            )
        )
    yield sessionmaker(bind=db_engine, expire_on_commit=False)
