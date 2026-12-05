"""Application settings, read from environment variables (and a local .env file in development).

Nothing secret has a default: the app refuses to start without DATABASE_URL and JWT_SECRET.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repository root is three levels up; the map data is shared with the frontend
_REPO_DATA_DIR = Path(__file__).resolve().parents[3] / "frontend" / "src" / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "TIET Navigator API"
    version: str = "2.0.0"
    environment: Literal["development", "test", "production"] = "development"

    database_url: str = Field(description="SQLAlchemy URL, e.g. postgresql+psycopg://user:pass@host/db")
    jwt_secret: SecretStr = Field(min_length=32, description="HMAC key for signing access tokens")
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_minutes: int = Field(default=60, ge=1, le=24 * 60)

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]
    campus_data_dir: Path = _REPO_DATA_DIR

    max_alternatives: int = Field(default=3, ge=0, le=5)
    max_request_bytes: int = 64 * 1024
    login_rate_limit: int = 10
    """Login/register attempts allowed per client IP per minute."""
    report_rate_limit: int = 20
    """Obstacle reports allowed per user per hour."""
    trust_proxy_headers: bool = False
    """Read the client IP from X-Forwarded-For. Enable only behind a proxy you control."""

    admin_email: str | None = None
    admin_password: SecretStr | None = None
    """Used by `python -m app.cli seed` to create the first administrator."""

    docs_enabled: bool = True
    log_level: str = "INFO"

    @field_validator("cors_origins")
    @classmethod
    def _no_wildcard_in_cors(cls, v: list[str]) -> list[str]:
        if "*" in v:
            raise ValueError("CORS_ORIGINS must list explicit origins; '*' is not allowed with credentials")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()  # required fields (DATABASE_URL, JWT_SECRET) come from the environment
