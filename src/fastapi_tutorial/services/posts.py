from fastapi import HTTPException, UploadFile, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy import select
from sqlalchemy.orm import Session

from fastapi_tutorial.models import Image, ImageAttachment, Post as PostModel
from fastapi_tutorial.models import User
from fastapi_tutorial.schema import CreatePost, Post, UpdatePost
from fastapi_tutorial.services.images import save_image


def get_posts(
    db: Session,
    q: str | None = None,
) -> Page[PostModel]:
    query = select(PostModel).order_by(PostModel.id)

    if q:
        query = query.where(PostModel.title.contains(q))

    return paginate(db, query)

def get_post(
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

def create_post(
    post: CreatePost,
    current_user: User,
    db: Session,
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
            saved_image, image_file_path = save_image(image, db)

            db.add(
                ImageAttachment(
                    image_id=saved_image.id,
                    attachable_type="post",
                    attachable_id=new_post.id,
                    collection="cover",
                    position=0,
                )
            )

        db.commit()
        db.refresh(new_post)

        return new_post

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
) -> PostModel:

    existing = _get_user_post(
        post_id=post_id,
        current_user=current_user,
        db=db,
    )

    for field, value in post.model_dump(exclude_unset=True).items():
        setattr(existing, field, value)

    db.commit()
    db.refresh(existing)

    return existing

def delete_post(
    post_id: int,
    current_user: User,
    db: Session,
) -> None:

    post = _get_user_post(
        post_id=post_id,
        current_user=current_user,
        db=db,
    )

    db.delete(post)
    db.commit()
    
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

    post_ids = [post.id for post in page.items]

    if not post_ids:
        return page

    image_query = (
        select(ImageAttachment, Image)
        .join(Image, Image.id == ImageAttachment.image_id)
        .where(
            ImageAttachment.attachable_type == "post",
            ImageAttachment.attachable_id.in_(post_ids),
            ImageAttachment.collection == "cover",
        )
    )

    results = db.execute(image_query).all()

    image_urls = {
        attachment.attachable_id: image.url
        for attachment, image in results
    }

    page.items = [
        Post.model_validate(post).model_copy(
            update={"cover_image_url": image_urls.get(post.id)}
        )
        for post in page.items
    ]

    return page
