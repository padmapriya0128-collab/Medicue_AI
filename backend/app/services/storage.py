from pathlib import Path
from uuid import uuid4

from app.core.config import settings


class StorageError(Exception):
    pass


class LocalStorage:
    """Local filesystem storage with containment checks for secure keys."""

    def __init__(self, base_path: str | Path):
        self.base_path = Path(base_path).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        candidate = (self.base_path / key).resolve()
        if candidate != self.base_path and self.base_path not in candidate.parents:
            raise StorageError("Invalid storage key.")
        return candidate

    def save(self, data: bytes, subdirectory: str, extension: str) -> str:
        if not extension.startswith("."):
            extension = f".{extension}"
        if "/" in extension or "\\" in extension:
            raise StorageError("Invalid extension.")
        relative = f"{subdirectory.strip('/')}/{uuid4().hex}{extension}"
        target = self._resolve(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return relative

    def path(self, key: str) -> Path:
        return self._resolve(key)

    def read(self, key: str) -> bytes:
        return self._resolve(key).read_bytes()

    def delete(self, key: str) -> None:
        path = self._resolve(key)
        if path.exists():
            path.unlink()


def get_storage() -> LocalStorage:
    return LocalStorage(settings.LOCAL_STORAGE_PATH)