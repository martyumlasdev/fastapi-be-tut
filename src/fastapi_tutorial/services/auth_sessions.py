from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from fastapi_tutorial.models import (
    RefreshToken,
    User,
    UserSession,
)
from fastapi_tutorial.security import (
    generate_refresh_token,
    hash_refresh_token,
)

REFRESH_TOKEN_EXPIRE_DAYS = 7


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
    expires_at = now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)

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
    """
    Rotate a refresh token and return:
        (user_session, new_raw_refresh_token)

    Reusing an already-consumed token revokes its session.
    """

    now = datetime.now(timezone.utc)
    token_hash = hash_refresh_token(raw_token)

    # Lock the token row to serialize concurrent refresh requests.
    token = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )

    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    # Lock the session as well.
    user_session = db.scalar(
        select(UserSession)
        .where(UserSession.id == token.session_id)
        .with_for_update()
    )

    if user_session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session",
        )

    # Reuse detection: a consumed token must never be accepted again.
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

    # Ensure the account is still allowed to authenticate.
    user = db.get(User, user_session.user_id)

    if user is None or not user.is_active or not user.is_email_verified:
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