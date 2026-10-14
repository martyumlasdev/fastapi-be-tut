from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordRequestForm
from itsdangerous import BadSignature, SignatureExpired
from sqlalchemy import select
from sqlalchemy.orm import Session

from fastapi_tutorial.core.config import settings
from fastapi_tutorial.db import get_db
from fastapi_tutorial.dependencies import DBSession
from fastapi_tutorial.models import Role, User
from fastapi_tutorial.schema import RegisterUser
from fastapi_tutorial.security import (
    create_access_token,
    get_password_hash,
    verify_password,
)
from fastapi_tutorial.services.email import send_email
from fastapi_tutorial.services.email_tokens import create_email_verification_token, create_email_verification_token, verify_email_verification_token

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post("/login")
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DBSession,
):
    user = db.scalar(
        select(User).where(User.email == form_data.username)
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not verify_password(
        form_data.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not user.is_email_verified:
        raise HTTPException(
            status_code=403,
            detail="Please verify your email before logging in.",
        )

    access_token = create_access_token(
        data={"sub": str(user.id)},
        expires_delta=timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        ),
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "roles": [
            role.name
            for role in user.roles
        ],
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

    background_tasks.add_task(
        send_email,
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