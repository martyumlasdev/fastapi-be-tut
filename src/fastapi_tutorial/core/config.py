from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MEDIA_ROOT = Path("media")
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    # ACCESS_TOKEN_EXPIRE_MINUTES: int
    API_BASE_URL: str 
    FRONTEND_BASE_URL: str 
    STORAGE_DISK: str = "local"

    # --- Email (SMTP) ---
    # Defaults target MailHog (see ~/Projects/infra/docker-compose.yml):
    # SMTP on localhost:1026, web UI on http://localhost:8026.
    # MailHog requires no credentials and no TLS.
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1026
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM_EMAIL: str = "noreply@example.com"
    SMTP_FROM_NAME: str = "FastAPI Tutorial"
    SMTP_STARTTLS: bool = False
    SMTP_SSL_TLS: bool = False
    SMTP_USE_CREDENTIALS: bool = False
    SMTP_VALIDATE_CERTS: bool = False

    DATABASE_URL: str

    APP_ENV: str

    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1)
    PASSWORD_RESET_EXPIRE_MINUTES: int = Field(default=30, ge=1)

    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"

    RATE_LIMIT_REDIS_URL: str 
    CACHE_REDIS_URL: str 
    CACHE_TTL_SECONDS: int 


    @model_validator(mode="after")
    def validate_production_security(self) -> Self:
        if self.APP_ENV != "production":
            return self

        if not self.COOKIE_SECURE:
            raise ValueError(
                "COOKIE_SECURE must be enabled in production"
            )

        if len(self.SECRET_KEY) < 32:
            raise ValueError(
                "SECRET_KEY must contain at least 32 characters"
            )

        if not self.FRONTEND_BASE_URL.startswith("https://"):
            raise ValueError(
                "FRONTEND_BASE_URL must use HTTPS in production"
            )

        if self.COOKIE_SAMESITE == "none" and not self.COOKIE_SECURE:
            raise ValueError(
                "SameSite=None requires Secure cookies"
            )

        return self

settings = Settings()
