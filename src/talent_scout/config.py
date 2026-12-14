"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for Vertex AI, Adzuna API, caching, and the agent."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Vertex AI (LLM)
    google_cloud_project: str = ""
    google_cloud_location: str = "global"
    vertex_model: str = "gemini-3.8-flash"
    vertex_batch_model: str = "gemini-3.5-flash-lite"
    vertex_fallback_model: str = "gemini-3.5-flash-lite"

    # Adzuna Jobs API
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""

    # API Budget & Caching
    adzuna_mock_mode: bool = True
    adzuna_results_per_page: int = 50
    adzuna_max_calls_per_run: int = 3
    adzuna_cache_ttl_hours: int = 24
    adzuna_cache_dir: Path = Path(".cache/adzuna")

    # Agent parameters
    default_currency: str = "USD"
    batch_size: int = 40
    min_relevant_postings: int = 10
    max_broaden_retries: int = 2

    # Server
    port: int = 8080


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
