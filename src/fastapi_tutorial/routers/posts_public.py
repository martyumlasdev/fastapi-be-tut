from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi_pagination import Page, Params

from fastapi_tutorial.dependencies import CacheDep, DBSession
from fastapi_tutorial.schema import Post
from fastapi_tutorial.services.posts import get_post, get_posts

router = APIRouter(prefix="/posts", tags=["public posts"])


@router.get("/", response_model=Page[Post])
def read_posts(
    db: DBSession,
    cache: CacheDep,
    params: Annotated[Params, Depends()],
    q: str | None = None,
) -> Page[Post]:
    return get_posts(db=db, cache=cache, params=params, q=q)


@router.get("/{post_id}", response_model=Post)
def read_post(post_id: int, db: DBSession, cache: CacheDep) -> Post:
    return get_post(post_id=post_id, db=db, cache=cache)
