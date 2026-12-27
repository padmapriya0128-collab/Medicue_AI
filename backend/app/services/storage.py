from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Protocol
from urllib.parse import quote
from uuid import uuid4

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def _extract_supabase_error(response: httpx.Response) -> str:
    """Return a short, secret-free error code/message from a Supabase error response."""
    code = ""
    message = ""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            raw_code = payload.get("error") or payload.get("code") or ""
            raw_msg = payload.get("message") or ""
            code = str(raw_code).strip()[:64]
            message = " ".join(str(raw_msg).split())[:160]
    except ValueError:
        message = ""
    if code and message and message.lower() != code.lower():
        return f"error={code} message={message}"
    if code:
        return f"error={code}"
    if message:
        return f"message={message}"
    return "no_detail"


class StorageError(Exception):
    pass


class StorageBackend(Protocol):
    def save(self, data: bytes, subdirectory: str, extension: str) -> str: ...
    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str: ...
    def read(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...
    def path(self, key: str) -> Path: ...


def _normalize_object_key(key: str) -> str:
    cleaned = (key or "").strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/") or ".." in cleaned.split("/"):
        raise StorageError("Invalid storage key.")
    return cleaned.strip("/")


class LocalStorage:
    """Local filesystem storage with containment checks for secure keys."""

    def __init__(self, base_path: str | Path):
        self.base_path = Path(base_path).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        normalized = _normalize_object_key(key)
        candidate = (self.base_path / normalized).resolve()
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

    def put(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        normalized = _normalize_object_key(key)
        target = self._resolve(normalized)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return normalized

    def path(self, key: str) -> Path:
        return self._resolve(key)

    def read(self, key: str) -> bytes:
        return self._resolve(key).read_bytes()

    def exists(self, key: str) -> bool:
        try:
            return self._resolve(key).is_file()
        except StorageError:
            return False

    def delete(self, key: str) -> None:
        path = self._resolve(key)
        if path.exists():
            path.unlink()


class SupabaseStorage:
    """Private Supabase Storage adapter using the REST API with service-role auth.

    Files remain strictly private in the configured bucket and are never exposed
    via public URLs. Access is always mediated by FastAPI auth/authorization.
    """

    def __init__(
        self,
        supabase_url: str,
        service_role_key: str,
        bucket: str,
        timeout_seconds: float = 30.0,
        client: httpx.Client | None = None,
    ):
        if not supabase_url or not service_role_key or not bucket:
            raise StorageError(
                "Supabase Storage requires SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, "
                "and SUPABASE_STORAGE_BUCKET."
            )
        self.base_url = supabase_url.rstrip("/")
        self.service_role_key = service_role_key
        self.bucket = bucket.strip("/")
        self.timeout_seconds = timeout_seconds
        self._client = client

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.service_role_key,
        }
        if not self.service_role_key.startswith("sb_secret_"):
            headers["Authorization"] = f"Bearer {self.service_role_key}"
        if extra:
            headers.update(extra)
        return headers

    def _object_url(self, key: str, *, info: bool = False) -> str:
        normalized = _normalize_object_key(key)
        encoded_key = quote(normalized, safe="/")
        prefix = "object/info" if info else "object"
        return f"{self.base_url}/storage/v1/{prefix}/{quote(self.bucket, safe='')}/{encoded_key}"

    def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        if self._client is not None:
            return self._client.request(method, url, **kwargs)
        with httpx.Client(timeout=self.timeout_seconds) as client:
            return client.request(method, url, **kwargs)

    def put(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        normalized = _normalize_object_key(key)
        try:
            response = self._request(
                "POST",
                self._object_url(normalized),
                content=data,
                headers=self._headers(
                    {
                        "Content-Type": content_type,
                        "x-upsert": "true",
                    }
                ),
            )
        except httpx.HTTPError as exc:
            raise StorageError(f"Failed to upload object to Supabase Storage: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            detail = _extract_supabase_error(response)
            logger.warning(
                "supabase_storage_upload_failed status=%d %s",
                response.status_code,
                detail,
            )
            raise StorageError(
                f"Supabase Storage upload failed with status {response.status_code} ({detail})."
            )
        return normalized

    def save(self, data: bytes, subdirectory: str, extension: str) -> str:
        if not extension.startswith("."):
            extension = f".{extension}"
        if "/" in extension or "\\" in extension:
            raise StorageError("Invalid extension.")
        relative = f"{subdirectory.strip('/')}/{uuid4().hex}{extension}"
        guessed, _ = mimetypes.guess_type(relative)
        return self.put(relative, data, content_type=guessed or "application/octet-stream")

    def read(self, key: str) -> bytes:
        try:
            response = self._request(
                "GET",
                self._object_url(key),
                headers=self._headers(),
            )
        except httpx.HTTPError as exc:
            raise StorageError(f"Failed to read object from Supabase Storage: {type(exc).__name__}") from exc

        if response.status_code == 404:
            raise FileNotFoundError(f"Object not found in storage: {key}")
        if response.status_code >= 400:
            raise StorageError(
                f"Supabase Storage read failed with status {response.status_code}."
            )
        return response.content

    def exists(self, key: str) -> bool:
        try:
            response = self._request(
                "HEAD",
                self._object_url(key),
                headers=self._headers(),
            )
        except httpx.HTTPError as exc:
            raise StorageError(
                f"Failed to check object in Supabase Storage: "
                f"{type(exc).__name__}"
            ) from exc

        if response.status_code == 200:
            return True

        if response.status_code == 404:
            return False

        raise StorageError(
            f"Supabase Storage existence check failed "
            f"with status {response.status_code}."
        )

    def delete(self, key: str) -> None:
        try:
            response = self._request(
                "DELETE",
                self._object_url(key),
                headers=self._headers(),
            )
        except httpx.HTTPError as exc:
            raise StorageError(f"Failed to delete object from Supabase Storage: {type(exc).__name__}") from exc

        if response.status_code not in (200, 204, 404):
            raise StorageError(
                f"Supabase Storage delete failed with status {response.status_code}."
            )

    def path(self, key: str) -> Path:
        raise StorageError("Remote Supabase Storage objects do not have a local filesystem path.")


def get_storage() -> StorageBackend:
    storage_type = (settings.STORAGE_TYPE or "local").strip().lower()
    if storage_type == "supabase":
        return SupabaseStorage(
            supabase_url=settings.SUPABASE_URL,
            service_role_key=settings.SUPABASE_SERVICE_ROLE_KEY,
            bucket=settings.SUPABASE_STORAGE_BUCKET,
            timeout_seconds=settings.SUPABASE_STORAGE_TIMEOUT_SECONDS,
        )
    if storage_type == "local":
        return LocalStorage(settings.LOCAL_STORAGE_PATH)
    raise StorageError(f"Unsupported STORAGE_TYPE: {settings.STORAGE_TYPE}")
