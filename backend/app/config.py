"""Application settings loaded strictly from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the QueueForge API and worker processes."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_NAME: str = "QueueForge"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://queueforge:queueforge@localhost:5432/queueforge",
        description="Async SQLAlchemy connection string for PostgreSQL.",
    )
    REDIS_URL: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection string for rate limiting, Pub/Sub, and circuit breakers.",
    )

    JWT_SECRET_KEY: str = Field(
        default="dev-only-change-me-in-production-min-32-chars",
        min_length=16,
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    CORS_ALLOWED_ORIGINS: list[str] = Field(
        default=["http://localhost:5173", "http://localhost:3000"]
    )

    # Security: block localhost/private CIDRs/metadata IPs in production.
    ALLOW_PRIVATE_WEBHOOK_TARGETS: bool = False

    # Rate limiting (Redis Lua Token Bucket)
    RATE_LIMIT_CAPACITY: int = 60
    RATE_LIMIT_REFILL_PER_SEC: float = 20.0

    # Worker settings
    WORKER_ID: str | None = None
    WORKER_CONCURRENCY: int = 10
    POLL_INTERVAL_SECONDS: float = 1.0
    LEASE_DURATION_SECONDS: int = 30
    REAPER_INTERVAL_SECONDS: float = 5.0
    SHUTDOWN_TIMEOUT_SECONDS: float = 20.0
    REDIS_WAKEUP_CHANNEL: str = "queueforge:jobs:wakeup"

    # Webhook delivery & retries
    WEBHOOK_CONNECT_TIMEOUT_SECONDS: float = 5.0
    WEBHOOK_READ_TIMEOUT_SECONDS: float = 10.0
    BACKOFF_BASE_SECONDS: float = 2.0
    BACKOFF_MAX_SECONDS: float = 300.0
    DEFAULT_MAX_ATTEMPTS: int = 5

    # Per-host circuit breaker
    CB_FAILURE_THRESHOLD: int = 5
    CB_RECOVERY_TIMEOUT_SEC: int = 30
    CB_DEFER_SECONDS: int = 15

    # Database pooling
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Normalize postgres:// or postgresql:// URLs to asyncpg driver format."""
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        if value.startswith("postgresql://") and "+asyncpg" not in value:
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value

    @field_validator("CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Accept either a JSON list or a comma-separated string of origins."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
