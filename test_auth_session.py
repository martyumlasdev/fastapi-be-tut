from sqlalchemy import select

from fastapi_tutorial.db import SessionLocal
from fastapi_tutorial.models import RefreshToken, User, UserSession
from fastapi_tutorial.security import hash_refresh_token
from fastapi_tutorial.services.auth_sessions import create_user_session

with SessionLocal() as db:
    user = db.scalar(select(User).limit(1))
    assert user is not None, "Seed a user first"

    session, raw_token = create_user_session(
        db=db,
        user=user,
        user_agent="FastAPI Tutorial",
        ip_address="127.0.0.1",
    )

    stored_token = db.scalar(
        select(RefreshToken).where(
            RefreshToken.session_id == session.id
        )
    )

    assert stored_token is not None
    assert stored_token.token_hash == hash_refresh_token(raw_token)
    assert stored_token.token_hash != raw_token

    print("Session ID:", session.id)
    print("User ID:", session.user_id)
    print("Expires at:", session.expires_at)
    print("Token stored securely:", True)