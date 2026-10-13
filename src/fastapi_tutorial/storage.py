from pathlib import Path
from typing import Protocol

from fastapi_tutorial.core.config import MEDIA_ROOT, settings


class StorageDisk(Protocol):
    name: str

    def save(self, path: str, content: bytes) -> None: ...
    def delete(self, path: str) -> None: ...
    def url(self, path: str) -> str: ...


class LocalStorage:
    name = "local"

    def save(self, path: str, content: bytes) -> None:
        file_path = MEDIA_ROOT / path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(content)

    def delete(self, path: str) -> None:
        (MEDIA_ROOT / path).unlink(missing_ok=True)

    def url(self, path: str) -> str:
        return f"/media/{path}"

def get_storage() -> StorageDisk:
    return get_storage_for_disk(settings.STORAGE_DISK)


def get_storage_for_disk(disk: str) -> StorageDisk:
    if disk == "local":
        return LocalStorage()

    raise ValueError(f"Unsupported storage disk: {disk}")