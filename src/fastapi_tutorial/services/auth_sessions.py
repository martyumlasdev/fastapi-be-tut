import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from fastapi_tutorial.core.config import settings
from fastapi_tutorial.models import (
    RefreshToken,
    User,
    UserSession,
)
from fastapi_tutorial.security import (
    generate_refresh_token,
    hash_refresh_token,
)


def create_user_session(
    db: Session,
    user: User,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[UserSession, str]:
    """
    Create a user session and its initial refresh token.

    Returns:
        (UserSession, raw_refresh_token)
    """

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    # Generate a cryptographically secure opaque token.
    raw_refresh_token = generate_refresh_token()

    # Create the device/login session.
    user_session = UserSession(
        user_id=user.id,
        expires_at=expires_at,
        user_agent=user_agent,
        ip_address=ip_address,
    )

    db.add(user_session)
    db.flush()  # INSERT session; populate session.id

    # Store only the token hash.
    refresh_token = RefreshToken(
        session_id=user_session.id,
        token_hash=hash_refresh_token(raw_refresh_token),
        expires_at=expires_at,
    )

    db.add(refresh_token)

    # Both records commit together.
    db.commit()
    db.refresh(user_session)

    return user_session, raw_refresh_token

def rotate_refresh_token(
    db: Session,
    raw_token: str,
) -> tuple[UserSession, str]:
    now = datetime.now(timezone.utc)
    token_hash = hash_refresh_token(raw_token)

    try:
        # Identify the token without locking it yet.
        token_record = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash
            )
        )

        if token_record is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )

        # Lock session first: consistent lock ordering.
        user_session = db.scalar(
            select(UserSession)
            .where(UserSession.id == token_record.session_id)
            .with_for_update()
        )

        if user_session is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid session",
            )

        # Lock token second, then re-read its current state.
        token = db.scalar(
            select(RefreshToken)
            .where(RefreshToken.id == token_record.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if token is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )

        if token.used_at is not None:
            user_session.revoked_at = now
            db.commit()

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token reuse detected; session revoked",
            )

        if (
            user_session.revoked_at is not None
            or user_session.expires_at <= now
            or token.revoked_at is not None
            or token.expires_at <= now
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh session expired or revoked",
            )

        user = db.get(User, user_session.user_id)

        if (
            user is None
            or not user.is_active
            or not user.is_email_verified
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User is not authorized",
            )

        new_raw_token = generate_refresh_token()

        new_token = RefreshToken(
            session_id=user_session.id,
            token_hash=hash_refresh_token(new_raw_token),
            expires_at=user_session.expires_at,
        )

        db.add(new_token)
        db.flush()

        token.used_at = now
        token.replaced_by_id = new_token.id
        user_session.last_used_at = now

        db.commit()

        return user_session, new_raw_token

    except Exception:
        db.rollback()
        raise

def revoke_session(
    db: Session,
    session_id: uuid.UUID,
    user_id: int,
) -> None:
    now = datetime.now(timezone.utc)

    db.execute(
        update(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    db.commit()


def revoke_all_user_sessions(
    db: Session,
    user_id: int,
) -> None:
    now = datetime.now(timezone.utc)

    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    db.commit()