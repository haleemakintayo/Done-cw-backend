"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Done API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    # Database (defaults to local SQLite; switch to PostgreSQL via DATABASE_URL)
    DATABASE_URL: str = "sqlite:///./done.db"

    # JWT & Security
    SECRET_KEY: str = "change-me-in-production-use-a-long-random-string"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS & Frontend links
    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:5173"]
    )
    FRONTEND_BASE_URL: str = "http://localhost:3000"

    # Accountability Partner invites
    PARTNER_INVITE_EXPIRE_DAYS: int = 7

    # AI Integration (Google Gemini Interactions API)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-4-hydrogen"


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
