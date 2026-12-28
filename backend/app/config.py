"""Configuración leída de variables de entorno (y de `.env` en desarrollo)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent

# Rutas absolutas: el .env se encuentra igual se lance el comando desde la raíz o desde backend/.
# Si existen los dos, el de backend/ tiene prioridad. Las variables de entorno reales (Docker,
# CI) siempre ganan a los archivos.
ENV_FILES = (PROJECT_DIR / ".env", BACKEND_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://radar:radar@localhost:5432/radar"
    cors_origins: list[str] = ["http://localhost:5173"]

    # Scrapers
    scraper_user_agent: str = "RadarDeRed/0.1 (proyecto de portfolio)"
    scraper_timeout_s: float = 20.0
    scraper_max_retries: int = 3
    scraper_min_interval_s: float = 1.0  # pausa mínima entre peticiones al mismo host


@lru_cache
def get_settings() -> Settings:
    return Settings()
