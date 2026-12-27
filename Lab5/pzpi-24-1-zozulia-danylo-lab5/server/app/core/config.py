"""Application settings loaded from environment variables or the .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Hosting services give the address of PostgreSQL without the driver; the server uses psycopg 3.
PLAIN_POSTGRES_SCHEMES = ("postgres://", "postgresql://")


class Settings(BaseSettings):
    """Typed configuration of the BedWise server part."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="BEDWISE_", extra="ignore")

    app_name: str = "BedWise API"
    api_prefix: str = "/api/v1"

    # Connection string for SQLAlchemy (PostgreSQL in production, SQLite in tests).
    database_url: str = "postgresql+psycopg://bedwise:bedwise@localhost:5432/bedwise"

    # Secret key and lifetime of JWT access tokens.
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_ttl_minutes: int = 60
    # Lifetime of refresh tokens that renew the access token without a password.
    refresh_ttl_days: int = 30

    # Supported interface languages; the first one is used by default.
    supported_locales: tuple[str, ...] = ("uk", "en")

    # Limits that protect the API from oversized requests.
    max_page_size: int = 100
    max_measurements_batch: int = 500

    # Backups and certificates are kept outside the database.
    data_dir: Path = Path("data")

    # The scheduler runs automation cycles in the background; tests switch it off.
    scheduler_enabled: bool = True

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, url: str) -> str:
        """Turn postgresql://... (as Render and other hosting services give it) into a SQLAlchemy URL."""
        for scheme in PLAIN_POSTGRES_SCHEMES:
            if url.startswith(scheme):
                return "postgresql+psycopg://" + url.removeprefix(scheme)
        return url


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance (read once per process)."""
    return Settings()
