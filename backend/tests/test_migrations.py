from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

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
    command.downgrade(config, "0001")
    command.upgrade(config, "head")
