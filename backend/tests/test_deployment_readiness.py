import httpx
import pytest

from app.core.config import Settings, settings
from app.core.database import is_sqlite_url, normalize_database_url
from app.services.storage import (
    LocalStorage,
    StorageError,
    SupabaseStorage,
    get_storage,
)


def test_normalize_database_url_and_dialect_detection():
    assert normalize_database_url("postgres://user:pass@host:5432/db") == (
        "postgresql+asyncpg://user:pass@host:5432/db"
    )
    assert normalize_database_url("postgresql://user:pass@host:5432/db") == (
        "postgresql+asyncpg://user:pass@host:5432/db"
    )
    assert normalize_database_url("postgresql+asyncpg://user:pass@host:5432/db") == (
        "postgresql+asyncpg://user:pass@host:5432/db"
    )
    assert normalize_database_url("sqlite+aiosqlite:///./medicue.db") == (
        "sqlite+aiosqlite:///./medicue.db"
    )
    assert is_sqlite_url("sqlite+aiosqlite:///./medicue.db") is True
    assert is_sqlite_url("postgresql+asyncpg://user:pass@host:5432/db") is False


def test_cors_origins_parses_csv_and_json():
    parsed_csv = Settings.parse_cors_origins(
        "https://medicue.vercel.app, https://preview.vercel.app"
    )
    assert parsed_csv == ["https://medicue.vercel.app", "https://preview.vercel.app"]

    parsed_json = Settings.parse_cors_origins(
        '["https://medicue.vercel.app", "https://staging.vercel.app"]'
    )
    assert parsed_json == ["https://medicue.vercel.app", "https://staging.vercel.app"]


def test_local_storage_roundtrip_and_traversal_blocked(tmp_path):
    storage = LocalStorage(tmp_path / "uploads")
    key = storage.save(b"hello-xray", "patients/p1/scans", ".png")
    assert storage.exists(key) is True
    assert storage.read(key) == b"hello-xray"

    det_key = storage.put("patients/p1/heatmaps/s1/effusion.png", b"cam-png", "image/png")
    assert det_key == "patients/p1/heatmaps/s1/effusion.png"
    assert storage.read(det_key) == b"cam-png"

    storage.delete(key)
    assert storage.exists(key) is False

    with pytest.raises(StorageError):
        storage.read("../outside.txt")
    with pytest.raises(StorageError):
        storage.put("/abs/escape.png", b"bad")


def test_supabase_storage_private_roundtrip_and_errors():
    objects: dict[str, bytes] = {}
    seen_headers: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(dict(request.headers))
        path = request.url.path
        if request.method == "POST":
            objects[path] = request.content
            return httpx.Response(200, json={"Key": path})
        if request.method == "GET":
            if path not in objects:
                return httpx.Response(404, json={"message": "Not found"})
            return httpx.Response(200, content=objects[path])
        if request.method == "HEAD":
            return httpx.Response(200 if path in objects else 404)
        if request.method == "DELETE":
            objects.pop(path, None)
            return httpx.Response(200, json={"message": "Deleted"})
        return httpx.Response(405)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    storage = SupabaseStorage(
        supabase_url="https://demo.supabase.co",
        service_role_key="service-role-secret",
        bucket="medicue-private",
        client=client,
    )

    key = storage.save(b"pdf-data", "patients/p1/reports", ".pdf")
    assert storage.exists(key) is True
    assert storage.read(key) == b"pdf-data"

    # Private auth headers sent on every request
    assert all(h.get("authorization") == "Bearer service-role-secret" for h in seen_headers)
    assert all(h.get("apikey") == "service-role-secret" for h in seen_headers)

    # Deterministic put for Grad-CAM heatmaps
    hm_key = storage.put("patients/p1/heatmaps/s1/effusion.png", b"png-bytes", "image/png")
    assert storage.read(hm_key) == b"png-bytes"

    # Remote objects do not expose a local filesystem path
    with pytest.raises(StorageError):
        storage.path(hm_key)

    # Delete and verify 404 -> FileNotFoundError
    storage.delete(key)
    assert storage.exists(key) is False
    with pytest.raises(FileNotFoundError):
        storage.read(key)

    # Traversal rejected
    with pytest.raises(StorageError):
        storage.read("../secret.png")

    client.close()


def test_get_storage_selection_and_validation(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE_TYPE", "local")
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(tmp_path / "local"))
    assert isinstance(get_storage(), LocalStorage)

    monkeypatch.setattr(settings, "STORAGE_TYPE", "supabase")
    monkeypatch.setattr(settings, "SUPABASE_URL", "")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "")
    with pytest.raises(StorageError):
        get_storage()

    monkeypatch.setattr(settings, "SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "secret")
    monkeypatch.setattr(settings, "SUPABASE_STORAGE_BUCKET", "medicue-private")
    assert isinstance(get_storage(), SupabaseStorage)


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (200, True),
        (404, False),
    ],
)
def test_supabase_storage_exists_handles_success_and_not_found(
    monkeypatch, status_code, expected
):
    storage = SupabaseStorage.__new__(SupabaseStorage)

    monkeypatch.setattr(
        storage, "_object_url", lambda key: "https://storage.test/object"
    )
    monkeypatch.setattr(storage, "_headers", lambda: {})

    def fake_request(method, url, **kwargs):
        return httpx.Response(status_code=status_code)

    monkeypatch.setattr(storage, "_request", fake_request)

    assert storage.exists("scans/test.png") is expected


@pytest.mark.parametrize("status_code", [401, 403, 500])
def test_supabase_storage_exists_raises_on_storage_errors(
    monkeypatch, status_code
):
    storage = SupabaseStorage.__new__(SupabaseStorage)

    monkeypatch.setattr(
        storage, "_object_url", lambda key: "https://storage.test/object"
    )
    monkeypatch.setattr(storage, "_headers", lambda: {})

    def fake_request(method, url, **kwargs):
        return httpx.Response(status_code=status_code)

    monkeypatch.setattr(storage, "_request", fake_request)

    with pytest.raises(StorageError, match=f"status {status_code}"):
        storage.exists("scans/test.png")


def test_supabase_storage_exists_raises_on_network_error(monkeypatch):
    storage = SupabaseStorage.__new__(SupabaseStorage)

    monkeypatch.setattr(
        storage, "_object_url", lambda key: "https://storage.test/object"
    )
    monkeypatch.setattr(storage, "_headers", lambda: {})

    def fake_request(method, url, **kwargs):
        raise httpx.ConnectError("Network unavailable")

    monkeypatch.setattr(storage, "_request", fake_request)

    with pytest.raises(StorageError, match="ConnectError"):
        storage.exists("scans/test.png")


def test_supabase_storage_headers_for_new_secret_key():
    storage = SupabaseStorage(
        supabase_url="https://demo.supabase.co",
        service_role_key="sb_secret_fake_test_value",
        bucket="medicue-private",
    )
    headers = storage._headers({"Content-Type": "image/png"})
    assert headers["apikey"] == "sb_secret_fake_test_value"
    assert "Authorization" not in headers
    assert headers["Content-Type"] == "image/png"


def test_supabase_storage_headers_for_legacy_service_role_jwt():
    legacy_key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.fake.payload"
    storage = SupabaseStorage(
        supabase_url="https://demo.supabase.co",
        service_role_key=legacy_key,
        bucket="medicue-private",
    )
    headers = storage._headers()
    assert headers["apikey"] == legacy_key
    assert headers["Authorization"] == f"Bearer {legacy_key}"


def test_supabase_storage_put_404_includes_sanitized_provider_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404,
            json={
                "statusCode": "404",
                "error": "NoSuchBucket",
                "message": "Bucket not found",
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    storage = SupabaseStorage(
        supabase_url="https://demo.supabase.co",
        service_role_key="sb_secret_fake_test_value",
        bucket="medicue-private",
        client=client,
    )
    with pytest.raises(StorageError, match="status 404.*error=NoSuchBucket.*Bucket not found"):
        storage.put("patients/p1/scans/test.png", b"png-bytes", "image/png")
    client.close()
