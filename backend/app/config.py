"""Application configuration with SQLite default and PostgreSQL override support."""

from functools import lru_cache
import json
import os
from typing import Annotated, List

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _default_database_url() -> str:
    # Vercel serverless filesystem is read-only outside /tmp.
    if os.getenv("VERCEL") == "1":
        return "sqlite:////tmp/epochguard.db"
    return "sqlite:///./epochguard.db"


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or `.env`."""

    app_name: str = "EpochGuard Gateway & QuickLife Demo API"
    app_version: str = "0.1.0"
    app_env: str = "development"
    database_url: str = _default_database_url()
    epochguard_api_key: str = "eg_demo_key_2026"
    gateway_rate_limit_per_minute: int = 120
    cors_origins: Annotated[List[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Normalize legacy postgres:// URLs for SQLAlchemy 2.0 compatibility."""
        if isinstance(value, str) and value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql://", 1)
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | List[str]) -> List[str]:
        """Support comma-separated CORS_ORIGINS env strings as well as JSON lists."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                return json.loads(stripped)
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
