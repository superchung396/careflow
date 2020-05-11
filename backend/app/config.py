"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "dev-insecure-secret-change-me-in-every-deployment"  # noqa: S105 - sentinel, rejected in prod


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="CAREFLOW_", extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://careflow:careflow@localhost:5432/careflow"

    jwt_secret: str = INSECURE_DEFAULT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = Field(default=60, ge=5, le=24 * 60)

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]
    log_level: str = "INFO"

    # Login throttling (per client IP + email)
    login_max_attempts: int = 5
    login_window_seconds: int = 300

    # Notifications
    notification_adapter: Literal["simulated", "webhook"] = "simulated"
    notification_webhook_url: str | None = None
    notification_webhook_secret: str = "dev-webhook-signing-secret"  # noqa: S105
    notification_max_attempts: int = 5
    worker_poll_seconds: float = 2.0
    worker_batch_size: int = 20

    @model_validator(mode="after")
    def _check_production_safety(self) -> "Settings":
        weak_secret = self.jwt_secret == INSECURE_DEFAULT_SECRET or len(self.jwt_secret) < 32
        if self.env == "production" and weak_secret:
            raise ValueError(
                "CAREFLOW_JWT_SECRET must be set to a random value of at least "
                "32 characters in production"
            )
        if self.notification_adapter == "webhook" and not self.notification_webhook_url:
            raise ValueError("CAREFLOW_NOTIFICATION_WEBHOOK_URL is required for webhook adapter")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
