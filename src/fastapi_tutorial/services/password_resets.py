from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from fastapi_tutorial.models import PasswordResetToken, User
from fastapi_tutorial.security import (
    generate_refresh_token,
    hash_refresh_token,
)

PASSWORD_RESET_EXPIRE_MINUTES = 30


def create_password_reset_token(
    db: Session,
    user: User,
) -> str:
    now = datetime.now(timezone.utc)

    raw_token = generate_refresh_token()

    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_token),
        expires_at=now + timedelta(
            minutes=PASSWORD_RESET_EXPIRE_MINUTES
        ),
    )

    db.add(reset_token)
    db.commit()

    return raw_token