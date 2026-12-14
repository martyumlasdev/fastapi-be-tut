from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr

from fastapi_tutorial.validators.password import StrongPassword


class User(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    email: str
    is_active: bool = True


class CreateUser(BaseModel):
    email: str
    first_name: str
    last_name: str
    password: str
    is_active: bool = True


class UpdateUser(BaseModel):
    email: str | None = None
    password: str | None = None
    is_active: bool | None = None


class UserSummary(BaseModel):
    id: int
    email: str

    model_config = ConfigDict(from_attributes=True)


class Post(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    title: str
    content: str
    published: bool = True
    user: UserSummary
    created_at: datetime | None = None
    cover_image_url: str | None = None


class PaginatedPosts(BaseModel):
    page: int
    skip: int
    limit: int
    posts: list[Post]


class CreatePost(BaseModel):
    title: str
    content: str
    published: bool = True
    # user_id: int


class UpdatePost(BaseModel):
    title: str | None = None
    content: str | None = None
    published: bool | None = None


class RoleInUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class Permission(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None


class RoleInAdminList(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    permissions: list[Permission]


class UserInAdminList(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    roles: list[RoleInUser]


class RegisterUser(BaseModel):
    email: str
    first_name: str
    last_name: str
    password: StrongPassword


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: StrongPassword


class NotificationResponse(BaseModel):
    id: int
    title: str
    message: str
    is_read: bool
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class NotificationReadResponse(BaseModel):
    message: str
