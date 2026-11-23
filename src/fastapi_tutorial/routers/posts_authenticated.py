from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi_pagination import Page

from fastapi_tutorial.core.rbac import require_permission
from fastapi_tutorial.dependencies import (
    CacheDep,
    CurrentUser,
    DBSession,
    get_current_user,
)
from fastapi_tutorial.schema import CreatePost, Post, UpdatePost
from fastapi_tutorial.services.posts import create_post as create_post_service
from fastapi_tutorial.services.posts import delete_post as delete_post_service
from fastapi_tutorial.services.posts import get_user_post as get_user_post_service
from fastapi_tutorial.services.posts import get_user_posts as get_user_posts_service
from fastapi_tutorial.services.posts import update_post as update_post_service

router = APIRouter(
    prefix="/my/posts",
    tags=["My Posts"],
)


@router.get("/", response_model=Page[Post], dependencies=[Depends(require_permission("post.read"))])
def read_my_posts(
    current_user: CurrentUser,
    db: DBSession,
) -> Page[Post]:
    return get_user_posts_service(
        current_user=current_user,
        db=db,
    )


@router.get("/{post_id}", response_model=Post, dependencies=[Depends(require_permission("post.read"))])
def read_my_post(
    post_id: int,
    current_user: CurrentUser,
    db: DBSession,
) -> Post:

    return get_user_post_service(
        post_id=post_id,
        current_user=current_user,
        db=db,
    )


@router.post(
    "/",
    response_model=Post,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("post.create"))],
  
)
def create_post(
    title: Annotated[str, Form()],
    content: Annotated[str, Form()],
    current_user: CurrentUser,
    db: DBSession,
    cache: CacheDep,
    published: Annotated[bool, Form()] = True,
    image: Annotated[UploadFile | None, File()] = None,
) -> Post:
    post = CreatePost(title=title, content=content, published=published)
    return create_post_service(
        post=post,
        current_user=current_user,
        db=db,
        image=image,
        cache=cache,
    )

@router.put("/{post_id}", response_model=Post, dependencies=[Depends(require_permission("post.update"))])
def update_post(
    post_id: int,
    current_user: CurrentUser,
    db: DBSession,
    cache: CacheDep,
    title: Annotated[str | None, Form()] = None,
    content: Annotated[str | None, Form()] = None,
    published: Annotated[bool | None, Form()] = None,
    image: Annotated[UploadFile | None, File()] = None,
) -> Post:
    provided = {
        field: value
        for field, value in {
            "title": title,
            "content": content,
            "published": published,
        }.items()
        if value is not None
    }

    post = UpdatePost(**provided)

    return update_post_service(
        post_id=post_id,
        post=post,
        current_user=current_user,
        db=db,
        image=image,
        cache=cache,
    )


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(
    post_id: int,
    current_user: CurrentUser,
    db: DBSession,
    cache: CacheDep
) -> None:
    delete_post_service(
        post_id=post_id,
        current_user=current_user, 
        db=db, 
        cache=cache
    )
