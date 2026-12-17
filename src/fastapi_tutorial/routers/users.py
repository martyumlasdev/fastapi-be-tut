from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy import select

from fastapi_tutorial.core.rbac import require_permission
from fastapi_tutorial.dependencies import CurrentUser, DBSession
from fastapi_tutorial.models import Role
from fastapi_tutorial.models import User as UserModel
from fastapi_tutorial.schema import CreateUser, UpdateUser, User
from fastapi_tutorial.security import get_password_hash

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/", response_model=Page[User])
def read_users(
    db: DBSession,
    current_user: Annotated[CurrentUser, Depends(require_permission("user.read"))],
    q: str | None = None,
) -> Page[User]:
    query = select(UserModel).order_by(UserModel.id)
    if q:
        query = query.where(UserModel.email.contains(q))
    return paginate(db, query)


@router.get("/{user_id}", response_model=User)
def read_user(
    user_id: int,
    current_user: Annotated[CurrentUser, Depends(require_permission("user.read"))],
    db: DBSession,
) -> UserModel:
    user = db.get(UserModel, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.post("/", response_model=User, status_code=status.HTTP_201_CREATED)
def create_user(
    user: CreateUser,
    current_user: Annotated[CurrentUser, Depends(require_permission("user.create"))],
    db: DBSession,
) -> UserModel:

    existing = db.scalar(select(UserModel).where(UserModel.email == user.email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email already registered")

    user_role = db.scalar(select(Role).where(Role.name == "user"))

    if user_role is None:
        raise HTTPException(
            status_code=500,
            detail="Default user role is not configured",
        )

    user_data = user.model_dump(exclude={"password"})
    user_data["password_hash"] = get_password_hash(user.password)
    new_user = UserModel(**user_data)
    new_user.roles.append(user_role)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@router.put("/{user_id}", response_model=User)
def update_user(
    user_id: int,
    user: UpdateUser,
    current_user: Annotated[CurrentUser, Depends(require_permission("user.update"))],
    db: DBSession,
) -> UserModel:
    existing = db.get(UserModel, user_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="User not found")

    updates = user.model_dump(exclude_unset=True)
    if "email" in updates:
        email_owner = db.scalar(
            select(UserModel).where(
                UserModel.email == updates["email"], UserModel.id != user_id
            )
        )
        if email_owner is not None:
            raise HTTPException(status_code=409, detail="Email already registered")

    if "password" in updates:
        updates["password_hash"] = get_password_hash(updates.pop("password"))

    for field, value in updates.items():
        setattr(existing, field, value)
    db.commit()
    db.refresh(existing)
    return existing


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    current_user: Annotated[CurrentUser, Depends(require_permission("user.delete"))],
    db: DBSession,
) -> None:
    user = db.get(UserModel, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    db.delete(user)
    db.commit()
