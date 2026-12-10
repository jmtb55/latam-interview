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


@lru_cache
def get_settings() -> Settings:
    return Settings()
