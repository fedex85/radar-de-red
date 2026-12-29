"""Configuración leída de variables de entorno (y de `.env` en desarrollo)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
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

    # Clasificación con IA
    llm_provider: Literal["groq", "anthropic"] = "groq"
    groq_api_key: SecretStr | None = None
    groq_model: str | None = None  # sin valor por defecto: Groq retira modelos a menudo
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-haiku-5-5"
    llm_timeout_s: float = 60.0
    llm_max_attempts: int = 3
    llm_min_interval_s: float = 2.0  # respeta los límites por minuto de los planes gratuitos
    classification_max_input_chars: int = 6000
    review_threshold: float = 0.9

    # Worker (hora de Madrid). Los boletines salen a primera hora; i-DE, una vez al mes.
    worker_bulletins_cron: str = "30 8,12 * * *"
    worker_capacity_cron: str = "15 9 * * *"
    worker_lookback_days: int = 14
    worker_classify_limit: int = 100


@lru_cache
def get_settings() -> Settings:
    return Settings()
