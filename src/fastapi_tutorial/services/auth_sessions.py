from datetime import datetime, timedelta, timezone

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