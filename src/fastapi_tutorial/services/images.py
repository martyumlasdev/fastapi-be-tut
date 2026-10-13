
# src/fastapi_tutorial/services/images.py

from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from PIL import Image as PILImage
from PIL import UnidentifiedImageError
from sqlalchemy.orm import Session

from fastapi_tutorial.core.config import MEDIA_ROOT
from fastapi_tutorial.models import Image
from fastapi_tutorial.storage import get_storage, get_storage_for_disk

IMAGE_DIR = MEDIA_ROOT / "images"
MAX_IMAGE_SIZE = 5 * 1024 * 1024

ALLOWED_FORMATS = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}


def save_image(file: UploadFile, db: Session) -> tuple[Image, Path]:
    contents = file.file.read(MAX_IMAGE_SIZE + 1)

    if not contents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image file is empty.",
        )

    if len(contents) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Image must not exceed 5 MB.",
        )

    try:
        with PILImage.open(BytesIO(contents)) as uploaded_image:
            image_format = uploaded_image.format
            uploaded_image.verify()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        PILImage.DecompressionBombError,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image file.",
        ) from None

    if image_format not in ALLOWED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only JPEG, PNG, and WebP images are allowed.",
        )

    mime_type, extension = ALLOWED_FORMATS[image_format]
    filename = f"{uuid4().hex}{extension}"

    IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    file_path = IMAGE_DIR / filename
    relative_path = f"images/{filename}"

    try:
        storage = get_storage()

        storage.save(relative_path, contents)
        file_path.write_bytes(contents)

        image = Image(
            disk=storage.name,
            path=relative_path,
            original_name=Path(file.filename or "upload").name[:255],
            mime_type=mime_type,
            size=len(contents),
        )

        db.add(image)
        db.flush()  # Obtain image.id without committing.

        return image, file_path

    except Exception:
        file_path.unlink(missing_ok=True)
        raise


def delete_image(image: Image) -> None:
    get_storage_for_disk(image.disk).delete(image.path)
