"""Settings read from environment variables (or a .env file)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "local"
    database_url: str = "postgresql+psycopg://users:users@localhost:5432/users"
    db_pool_size: int = 5
    db_max_overflow: int = 2
    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "json"
    google_cloud_project: str | None = None

    api_key_hashes: str = ""
    rate_limit_requests: int = 600
    rate_limit_window_seconds: int = 60
    auth_failure_limit: int = 20
    auth_failure_window_seconds: int = 300
    max_body_bytes: int = 16 * 1024
    trusted_proxy_hops: int = 0
    docs_enabled: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
