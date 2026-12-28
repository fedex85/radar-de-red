"""Configuración leída de variables de entorno (y de `.env` en desarrollo)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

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
