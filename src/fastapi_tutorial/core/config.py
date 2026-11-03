from pathlib import Path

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
    ACCESS_TOKEN_EXPIRE_MINUTES: int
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


settings = Settings()
