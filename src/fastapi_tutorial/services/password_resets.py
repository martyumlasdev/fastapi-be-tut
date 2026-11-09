from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from fastapi_tutorial.models import PasswordResetToken, User, UserSession
from fastapi_tutorial.security import (
    generate_refresh_token,
    get_password_hash,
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


def reset_password_with_token(
    db: Session,
    raw_token: str,
    new_password: str,
) -> None:
    now = datetime.now(timezone.utc)
    token_hash = hash_refresh_token(raw_token)

    try:
        token = db.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == token_hash)
            .with_for_update()
        )

        if token is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired password reset token",
            )

        if token.used_at is not None or token.expires_at <= now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired password reset token",
            )

        user = db.scalar(
            select(User)
            .where(User.id == token.user_id)
            .with_for_update()
        )

        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired password reset token",
            )

        # user.password_hash = get_password_hash(new_password)
        # token.used_at = datetime.now(timezone.utc)

        reset_at = datetime.now(timezone.utc)

        user.password_hash = get_password_hash(new_password)

        # Consume the submitted token.
        token.used_at = reset_at

        # Invalidate all other outstanding reset tokens.
        db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.id != token.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=reset_at)
        )

        db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=token.used_at)
        )

        db.commit()

    except Exception:
        db.rollback()
        raise