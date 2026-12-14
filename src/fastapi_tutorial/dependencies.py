from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, Query, Request, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from redis import Redis
from sqlalchemy.orm import Session

from fastapi_tutorial.core.config import settings
from fastapi_tutorial.db import get_db
from fastapi_tutorial.models import User, UserSession

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_pagination(skip: int = 0, limit: int = Query(default=10, le=100)):

    return {"skip": skip, "limit": limit}


def get_current_page(
    pagination: Annotated[dict, Depends(get_pagination)],
):
    return pagination["skip"] // pagination["limit"] + 1


# def get_current_user(
#     token: Annotated[str, Depends(oauth2_scheme)],
#     db: Session = Depends(get_db),
# ) -> User:

#     credentials_exception = HTTPException(
#         status_code=status.HTTP_401_UNAUTHORIZED,
#         detail="Could not validate credentials",
#         headers={"WWW-Authenticate": "Bearer"},
#     )

#     try:
#         payload = jwt.decode(
#             token,
#             settings.SECRET_KEY,
#             algorithms=[settings.ALGORITHM],
#             options={"require": ["sub", "sid", "exp"]},
#         )

#         user_id = payload.get("sub")
#         session_id = UUID(payload["sid"])

#         if not isinstance(user_id, str) or not user_id.isdigit():
#             raise credentials_exception

#     except (InvalidTokenError, ValueError, TypeError, KeyError):
#         raise credentials_exception

#     user_session = db.get(UserSession, session_id)

#     if (
#         user_session is None
#         or user_session.user_id != int(user_id)
#         or user_session.revoked_at is not None
#         or user_session.expires_at <= datetime.now(timezone.utc)
#     ):
#         raise credentials_exception

#     user = db.get(User, int(user_id))

#     if user is None:
#         raise credentials_exception

#     if not user.is_active or not user.is_email_verified:
#         raise HTTPException(
#             status_code=status.HTTP_403_FORBIDDEN,
#             detail="Your account is inactive.",
#         )

#     return user


def verify_api_key(
    x_api_key: str | None = Header(default=None),
):
    if x_api_key != "my-secret-key":
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
        )


def get_cache(request: Request) -> Redis:
    return request.app.state.cache_redis


def get_current_user_session(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Session = Depends(get_db),
) -> tuple[User, UserSession]:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"require": ["sub", "sid", "exp"]},
        )

        user_id = payload.get("sub")
        session_id = UUID(payload["sid"])

        if not isinstance(user_id, str) or not user_id.isdigit():
            raise credentials_exception

    except (InvalidTokenError, ValueError, TypeError, KeyError):
        raise credentials_exception

    user_session = db.get(UserSession, session_id)

    if (
        user_session is None
        or user_session.user_id != int(user_id)
        or user_session.revoked_at is not None
        or user_session.expires_at <= datetime.now(UTC)
    ):
        raise credentials_exception

    user = db.get(User, int(user_id))

    if user is None:
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is inactive.",
        )

    return user, user_session


def get_current_user(
    auth: Annotated[
        tuple[User, UserSession],
        Depends(get_current_user_session),
    ],
) -> User:
    return auth[0]


CurrentUser = Annotated[User, Depends(get_current_user)]
DBSession = Annotated[Session, Depends(get_db)]
Pagination = Annotated[dict, Depends(get_pagination)]
CacheDep = Annotated[Redis, Depends(get_cache)]
AuthenticatedSession = Annotated[
    tuple[User, UserSession],
    Depends(get_current_user_session),
]
