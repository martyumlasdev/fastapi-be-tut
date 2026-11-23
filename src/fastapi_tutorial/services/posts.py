import hashlib
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from fastapi_pagination import Page, Params
from fastapi_pagination.ext.sqlalchemy import paginate
from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from fastapi_tutorial.core.cache import bump_version, get_json, get_version, set_json
from fastapi_tutorial.core.config import settings
from fastapi_tutorial.models import Image, ImageAttachment, User
from fastapi_tutorial.models import Post as PostModel
from fastapi_tutorial.schema import CreatePost, Post, UpdatePost
from fastapi_tutorial.services.images import delete_image, save_image


def _cover_image_urls(
    db: Session,
    post_ids: list[int],
) -> dict[int, str]:
    if not post_ids:
        return {}

    query = (
        select(ImageAttachment, Image)
        .join(Image, Image.id == ImageAttachment.image_id)
        .where(
            ImageAttachment.attachable_type == "post",
            ImageAttachment.attachable_id.in_(post_ids),
            ImageAttachment.collection == "cover",
        )
    )

    results = db.execute(query).all()

    return {
        attachment.attachable_id: image.url
        for attachment, image in results
    }


def _get_cover_attachment(
    db: Session,
    post_id: int,
) -> ImageAttachment | None:
    return db.scalar(
        select(ImageAttachment).where(
            ImageAttachment.attachable_type == "post",
            ImageAttachment.attachable_id == post_id,
            ImageAttachment.collection == "cover",
        )
    )


def _replace_cover_image(
    db: Session,
    post_id: int,
    image: UploadFile,
) -> tuple[Image | None, Path]:
    existing = _get_cover_attachment(db, post_id)
    old_image: Image | None = None

    if existing is not None:
        old_image = db.get(Image, existing.image_id)
        db.delete(existing)

        if old_image is not None:
            db.delete(old_image)

    saved_image, file_path = save_image(image, db)

    db.add(
        ImageAttachment(
            image_id=saved_image.id,
            attachable_type="post",
            attachable_id=post_id,
            collection="cover",
            position=0,
        )
    )

    return old_image, file_path


def _serialize_post(post: PostModel, cover_image_url: str | None) -> Post:
    return Post.model_validate(post).model_copy(
        update={"cover_image_url": cover_image_url}
    )


def _get_posts_from_db(
    db: Session,
    params: Params,
    q: str | None = None,
) -> Page[PostModel]:
    query = select(PostModel).order_by(PostModel.id)

    if q:
        query = query.where(PostModel.title.contains(q))

    page = paginate(db, query, params=params)

    image_urls = _cover_image_urls(db, [post.id for post in page.items])

    page.items = [
        _serialize_post(post, image_urls.get(post.id))
        for post in page.items
    ]
    
    return Page[Post].model_validate(page.model_dump())

def get_post(
    post_id: int,
    db: Session,
    cache: Redis
) -> PostModel:

    version = get_version(cache, "posts")

    key = (
        f"posts:detail:v{version}:id={post_id}"
        if version is not None
        else None
    )

    if key is not None:
        cached = get_json(cache, key)

        if cached is not None:
            return Post.model_validate(cached)

    post = db.get(PostModel, post_id)

    if post is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    image_urls = _cover_image_urls(db, [post.id])

    result = _serialize_post(
        post,
        image_urls.get(post.id),
    )

    if key is not None:
        set_json(
            cache,
            key,
            result.model_dump(mode="json"),
            ttl=settings.CACHE_TTL_SECONDS,
        )

    return result

def create_post(
    post: CreatePost,
    current_user: User,
    db: Session,
    cache: Redis,
    image: UploadFile | None = None,
) -> PostModel:
    image_file_path = None

    try:
        new_post = PostModel(
            title=post.title,
            content=post.content,
            published=post.published,
            user=current_user,
        )

        db.add(new_post)
        db.flush()

        if image is not None:
            _, image_file_path = _replace_cover_image(
                db=db,
                post_id=new_post.id,
                image=image,
            )

        db.commit()
        db.refresh(new_post)
        bump_version(cache, "posts")
        
        image_urls = _cover_image_urls(db, [new_post.id])

        return _serialize_post(new_post, image_urls.get(new_post.id))

    except Exception:
        db.rollback()

        if image_file_path is not None:
            image_file_path.unlink(missing_ok=True)

        raise


def update_post(
    post_id: int,
    post: UpdatePost,
    current_user: User,
    db: Session,
    cache: Redis,
    image: UploadFile | None = None,
) -> PostModel:

    existing = _get_user_post(
        post_id=post_id,
        current_user=current_user,
        db=db,
    )

    for field, value in post.model_dump(exclude_unset=True).items():
        setattr(existing, field, value)

    old_image: Image | None = None
    new_file_path: Path | None = None

    try:
        if image is not None:
            old_image, new_file_path = _replace_cover_image(
                db=db,
                post_id=existing.id,
                image=image,
            )

        db.commit()
        bump_version(cache, "posts")

    except Exception:
        db.rollback()

        if new_file_path is not None:
            new_file_path.unlink(missing_ok=True)

        raise

    if old_image is not None:
        delete_image(old_image)

    db.refresh(existing)

    image_urls = _cover_image_urls(db, [existing.id])

    return _serialize_post(existing, image_urls.get(existing.id))

def delete_post(
    post_id: int,
    current_user: User,
    db: Session,
    cache: Redis,
) -> None:

    post = _get_user_post(
        post_id=post_id,
        current_user=current_user,
        db=db,
    )

    db.delete(post)
    db.commit()
    bump_version(cache, "posts")
    
def _get_post(
    post_id: int,
    db: Session,
) -> PostModel:

    post = db.get(PostModel, post_id)

    if post is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    return post

def _get_user_post(
    post_id: int,
    current_user: User,
    db: Session,
) -> PostModel:

    post = _get_post(
        post_id=post_id,
        db=db,
    )

    if post is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    if post.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this post",
        )

    return post

def get_user_post(
    post_id: int,
    current_user: User,
    db: Session,
) -> Post:

    post = _get_user_post(
        post_id=post_id,
        current_user=current_user,
        db=db,
    )

    image_urls = _cover_image_urls(db, [post.id])

    return _serialize_post(post, image_urls.get(post.id))

def get_user_posts(
    current_user: User,
    db: Session,
) -> Page[PostModel]:

    query = (
        select(PostModel)
        .where(PostModel.user_id == current_user.id)
        .order_by(PostModel.id)
    )

    page = paginate(db, query)

    image_urls = _cover_image_urls(db, [post.id for post in page.items])

    page.items = [
        _serialize_post(post, image_urls.get(post.id))
        for post in page.items
    ]

    return page


def get_posts(
    db: Session,
    cache: Redis,
    params: Params,
    q: str | None = None,
) -> Page[Post]:
    normalized_q = q or ""
    query_hash = hashlib.sha256(
        normalized_q.encode("utf-8")
    ).hexdigest()[:16]

    version = get_version(cache, "posts")

    key = (
        f"posts:list:v{version}:"
        f"page={params.page}:"
        f"size={params.size}:"
        f"q={query_hash}"
    )

    cached = get_json(cache, key)

    if cached is not None:
        return Page[Post].model_validate(cached)

    page = _get_posts_from_db(db=db, q=q, params=params)

    set_json(
        cache,
        key,
        page.model_dump(mode="json"),
        ttl=settings.CACHE_TTL_SECONDS,
    )

    return page