from io import StringIO

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text

from app.config import get_settings
from tests.conftest import alembic_config, requires_db


def test_migrations_have_a_single_head() -> None:
    """Evita ramas sueltas en el historial de migraciones."""
    assert len(ScriptDirectory.from_config(alembic_config()).get_heads()) == 1


@requires_db
def test_models_match_migrations(db_engine: Engine) -> None:
    """Falla si alguien cambia un modelo y olvida crear la migración."""
    command.check(alembic_config())


@requires_db
def test_downgrade_and_upgrade_again(db_engine: Engine) -> None:
    config = alembic_config()
    with db_engine.begin() as connection:  # datos reales que la bajada tiene que soportar
        connection.execute(
            text(
                "INSERT INTO sources (code, name, base_url, scraper_type) VALUES "
                "('t-file', 'Prueba', 'https://example.test', 'file') ON CONFLICT DO NOTHING"
            )
        )
    command.downgrade(config, "0001")
    command.upgrade(config, "head")


def test_password_with_percent_sign(monkeypatch: pytest.MonkeyPatch) -> None:
    """El "%" es especial en la configuración de Alembic."""
    url = "postgresql+psycopg://u:a%25b@localhost/radar"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    try:
        output = StringIO()
        config = alembic_config()
        config.output_buffer = output
        command.upgrade(config, "head", sql=True)  # genera el SQL sin conectarse
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
    assert "CREATE TABLE digests" in output.getvalue()
