from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Cookie,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from fastapi.security import OAuth2PasswordRequestForm
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from fastapi_tutorial.core.config import settings
from fastapi_tutorial.db import get_db
from fastapi_tutorial.dependencies import CurrentUser, DBSession, oauth2_scheme
from fastapi_tutorial.models import Role, User, UserSession
from fastapi_tutorial.schema import (
    ForgotPasswordRequest,
    RegisterUser,
    ResetPasswordRequest,
)
from fastapi_tutorial.security import (
    create_access_token,
    get_password_hash,
    verify_password,
)
from fastapi_tutorial.security_csrf import require_trusted_origin
from fastapi_tutorial.services.auth_sessions import (
    create_user_session,
    revoke_all_user_sessions,
    revoke_session,
    rotate_refresh_token,
)
from fastapi_tutorial.services.email import send_email
from fastapi_tutorial.services.email_tokens import (
    create_email_verification_token,
    verify_email_verification_token,
)
from fastapi_tutorial.services.notification_records import create_notification
from fastapi_tutorial.services.notifications import queue_email_notification
from fastapi_tutorial.services.password_resets import create_password_reset_token
from fastapi_tutorial.tasks.email import send_email_task

serializer = URLSafeTimedSerializer(settings.SECRET_KEY)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post("/login")
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    response: Response,
    db: DBSession,
):

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect email or password",
        headers={"WWW-Authenticate": "Bearer"},
    )

    user = db.scalar(
        select(User).where(User.email == form_data.username)
    )

    if user is None or not verify_password(
        form_data.password,
        user.password_hash,
    ):
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is inactive.",
        )

    if not user.is_email_verified:
        raise HTTPException(
            status_code=403,
            detail="Please verify your email before logging in.",
        )
    
    user_session, refresh_token = create_user_session(
        db=db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )

    access_token = create_access_token(
        data={
            "sub": str(user.id), 
            "sid": str(user_session.id)
        },
        expires_delta=timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        ),
    )
    
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=False,  # Local HTTP development only
        samesite="lax",
        path="/auth",
        max_age=7 * 24 * 60 * 60,
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "roles": [role.name for role in user.roles],
    }

@router.get("/verify-email")
def verify_email(
    token: str,
    db: DBSession,
):
    try:
        user_id = verify_email_verification_token(token)
    except SignatureExpired:
        raise HTTPException(
            status_code=400,
            detail="Verification link has expired.",
        )
    except BadSignature:
        raise HTTPException(
            status_code=400,
            detail="Invalid verification link.",
        )

    user = db.scalar(
        select(User).where(User.id == user_id)
    )

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found.",
        )

    if user.is_email_verified:
        return {"message": "Email already verified."}

    user.is_email_verified = True
    db.commit()

    return {"message": "Email verified successfully."}

@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    user: RegisterUser,
    background_tasks: BackgroundTasks,
    db: DBSession,
):
    existing = db.scalar(
        select(User).where(User.email == user.email)
    )

    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    user_role = db.scalar(
        select(Role).where(Role.name == "user")
    )

    if user_role is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Default user role is not configured",
        )

    new_user = User(
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        password_hash=get_password_hash(user.password),
        is_active=True,
        is_email_verified=False,
    )
    new_user.roles.append(user_role)

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    create_notification(
        db,
        user_id=new_user.id,
        title="Welcome!",
        message="Your account has been created. Please verify your email address.",
    )

    token = create_email_verification_token(new_user.id)
    verification_url = (
        f"{settings.API_BASE_URL}/auth/verify-email"
        f"?token={token}"
    )

    # await send_email(
    #     recipient=new_user.email,
    #     subject="Verify your email",
    #     body=(
    #         "<h1>Verify your email</h1>"
    #         "<p>Please click the link below to verify your account.</p>"
    #         f'<p><a href="{verification_url}">Verify email</a></p>'
    #     ),
    # )

    # background_tasks.add_task(
    #     send_email,
    #     recipient=new_user.email,
    #     subject="Verify your email",
    #     body=(
    #         "<h1>Verify your email</h1>"
    #         "<p>Please click the link below to verify your account.</p>"
    #         f'<p><a href="{verification_url}">Verify email</a></p>'
    #     ),
    # )



    queue_email_notification(
        recipient=new_user.email,
        subject="Verify your email",
        body=(
            "<h1>Verify your email</h1>"
            "<p>Please click the link below to verify your account.</p>"
            f'<p><a href="{verification_url}">Verify email</a></p>'
        ),
    )

    return {
        "message": "Registration successful. Please check your email.",
    }


# def create_password_reset_token(user_id: int) -> str:
#     return serializer.dumps(
#         {"user_id": user_id},
#         salt="password-reset",
#     )


def verify_password_reset_token(
    token: str,
    max_age: int = 1800,
) -> int:
    data = serializer.loads(
        token,
        salt="password-reset",
        max_age=max_age,
    )
    return int(data["user_id"])


@router.post("/forgot-password")
def forgot_password(
    request: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: DBSession,
):
    user = db.scalar(
        select(User).where(User.email == request.email)
    )

    # Return the same message whether the account exists or not.
    message = {
        "message": (
            "If that email is registered, "
            "a password reset link will be sent."
        )
    }

    if user is None:
        return message

    token = create_password_reset_token(db, user)

    reset_url = (
        f"{settings.FRONTEND_BASE_URL}"
        f"/reset-password?token={token}"
    )

    # background_tasks.add_task(
    #     send_email,
    #     recipient=user.email,
    #     subject="Reset your password",
    #     body=(
    #         "<h1>Reset your password</h1>"
    #         "<p>Click the link below to reset your password.</p>"
    #         f'<p><a href="{reset_url}">Reset password</a></p>'
    #         "<p>This link expires in 30 minutes.</p>"
    #     ),
    # )

    queue_email_notification(
        recipient=user.email,
        subject="Reset your password",
        body=(
            "<h1>Reset your password</h1>"
            "<p>Click the link below to reset your password.</p>"
            f'<p><a href="{reset_url}">Reset password</a></p>'
            "<p>This link expires in 30 minutes.</p>"
        ),
    )

    return message

@router.post("/reset-password")
def reset_password(
    request: ResetPasswordRequest,
    db: DBSession,
):
    try:
        user_id = verify_password_reset_token(request.token)
    except SignatureExpired:
        raise HTTPException(
            status_code=400,
            detail="Password reset link has expired.",
        )
    except BadSignature:
        raise HTTPException(
            status_code=400,
            detail="Invalid password reset link.",
        )

    user = db.scalar(
        select(User).where(User.id == user_id)
    )

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found.",
        )

    # user.password_hash = get_password_hash(
    #     request.new_password
    # )

    # db.commit()

    user.password_hash = get_password_hash(request.new_password)

    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(timezone.utc))
    )

    db.commit()

    return {"message": "Password reset successfully."}

@router.post("/refresh")
def refresh_access_token(
    response: Response,
    db: DBSession,
    refresh_token: Annotated[str | None, Cookie()] = None,
    _: None = Depends(require_trusted_origin),
):
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token",
        )

    user_session, new_refresh_token = rotate_refresh_token(
        db=db,
        raw_token=refresh_token,
    )

    access_token = create_access_token(
        data={
            "sub": str(user_session.user_id),
            "sid": str(user_session.id),
        },
        expires_delta=timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        ),
    )

    response.set_cookie(
        key="refresh_token",
        value=new_refresh_token,
        httponly=True,
        secure=False,  # Local HTTP only
        samesite="lax",
        path="/auth",
        max_age=max(
            0,
            int(
                (
                    user_session.expires_at
                    - datetime.now(timezone.utc)
                ).total_seconds()
            ),
        )
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
    }

@router.post("/logout")
def logout(
    response: Response,
    current_user: CurrentUser,
    token: Annotated[str, Depends(oauth2_scheme)],
    db: DBSession,
):
    payload = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
        options={"require": ["sub", "sid", "exp"]},
    )

    session_id = UUID(payload["sid"])

    revoke_session(
        db=db,
        session_id=session_id,
        user_id=current_user.id,
    )

    response.delete_cookie(
        key="refresh_token",
        path="/auth",
        samesite="lax",
    )

    return {"message": "Logged out successfully"}


@router.post("/logout-all")
def logout_all(
    response: Response,
    current_user: CurrentUser,
    db: DBSession,
):
    revoke_all_user_sessions(
        db=db,
        user_id=current_user.id,
    )

    response.delete_cookie(
        key="refresh_token",
        path="/auth",
        samesite="lax",
    )

    return {"message": "Logged out from all devices"}