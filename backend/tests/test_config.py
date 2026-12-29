from pathlib import Path

import pytest

from app.config import ENV_FILES, PROJECT_DIR, Settings


def test_env_files_are_absolute_and_include_project_root() -> None:
    assert all(path.is_absolute() for path in ENV_FILES)
    assert PROJECT_DIR / ".env" in ENV_FILES


def test_reads_env_file_regardless_of_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=postgresql+psycopg://u:p@localhost:55432/radar\n")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.chdir(tmp_path / "..")  # otra carpeta distinta de la del archivo

    settings = Settings(_env_file=(env_file,))

    assert settings.database_url.endswith("@localhost:55432/radar")


def test_env_example_is_valid_and_has_optional_features_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Quien copie el ejemplo tal cual debe poder arrancar, sin IA ni correo."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    example = PROJECT_DIR / ".env.example"
    settings = Settings(_env_file=example)

    assert settings.groq_api_key is not None
    assert settings.groq_api_key.get_secret_value() == ""
    assert not settings.groq_model
    assert not settings.digest_enabled
    assert settings.digest_technology_set == frozenset()
    assert settings.smtp_security == "starttls"
    # python-dotenv descarta los comentarios al final de la línea, pero Docker Compose no siempre.
    lines = example.read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if not line.startswith("#") and " #" in line] == []
