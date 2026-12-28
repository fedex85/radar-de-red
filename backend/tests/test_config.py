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
