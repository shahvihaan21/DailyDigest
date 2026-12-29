from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Daily Digest"
    app_env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000

    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'daily_digest.db').as_posix()}"
    sources_seed_path: str = str(PROJECT_ROOT / "data" / "sources.json")

    default_refresh_interval_minutes: int = 60
    feed_request_timeout_seconds: int = 12
    feed_max_items_per_source: int = 40
    user_agent: str = "DailyDigest/1.0 (+http://localhost:8000)"
    refresh_cooldown_seconds: int = 15

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
