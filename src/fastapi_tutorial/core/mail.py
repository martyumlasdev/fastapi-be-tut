from fastapi_mail import ConnectionConfig, FastMail
from pydantic import SecretStr

from fastapi_tutorial.core.config import settings

mail_config = ConnectionConfig(
    MAIL_USERNAME=settings.SMTP_USERNAME or "",
    MAIL_PASSWORD=SecretStr(settings.SMTP_PASSWORD or ""),
    MAIL_FROM=settings.SMTP_FROM_EMAIL,
    MAIL_FROM_NAME=settings.SMTP_FROM_NAME,
    MAIL_PORT=settings.SMTP_PORT,
    MAIL_SERVER=settings.SMTP_HOST,
    MAIL_STARTTLS=settings.SMTP_STARTTLS,
    MAIL_SSL_TLS=settings.SMTP_SSL_TLS,
    USE_CREDENTIALS=settings.SMTP_USE_CREDENTIALS,
    VALIDATE_CERTS=settings.SMTP_VALIDATE_CERTS,
)

mail = FastMail(mail_config)
