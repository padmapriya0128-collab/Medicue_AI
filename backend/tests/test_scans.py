import io
from pathlib import Path

import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian
from sqlalchemy import select

from app.core.config import settings
from app.main import app
from app.models.user import Scan, User

PATIENT_PASSWORD = "Password123"
DOCTOR_PASSWORD = "DoctorPass123"

PATIENT_REGISTER = {
    "fullName": "Alice Patient",
    "email": "alice.patient@example.com",
    "phone": "+1234567890",
    "password": PATIENT_PASSWORD,
    "confirmPassword": PATIENT_PASSWORD,
}

DOCTOR_REGISTER = {
    "fullName": "Dr. Carol Doctor",
    "email": "carol.doctor@example.com",
    "specialty": "Cardiology",
    "registrationNumber": "REG-CAROL-001",
    "password": DOCTOR_PASSWORD,
}


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    storage_root = tmp_path / "uploads"
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(storage_root))
    return storage_root


def _png_bytes(width=16, height=16, color=(120, 40, 40)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return buffer.getvalue()


def _jpeg_bytes(width=16, height=16) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (40, 120, 40)).save(buffer, format="JPEG")
    return buffer.getvalue()


def _dicom_bytes(width=8, height=8) -> bytes:
    array = np.arange(width * height, dtype=np.int16).reshape(height, width)
    file_meta = FileMetaDataset()
    file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    dataset = FileDataset(
        "scan.dcm", {}, file_meta=file_meta, preamble=b"\0" * 128
    )
    dataset.Rows = width
    dataset.Columns = height
    dataset.BitsAllocated = 16
    dataset.BitsStored = 16
    dataset.HighBit = 15
    dataset.PixelRepresentation = 0
    dataset.SamplesPerPixel = 1
    dataset.PhotometricInterpretation = "MONOCHROME2"
    dataset.PixelData = array.tobytes()
    dataset.is_little_endian = True
    dataset.is_implicit_VR = False
    buffer = io.BytesIO()
    dataset.save_as(buffer)
    return buffer.getvalue()


async def _register_patient(client: AsyncClient, payload=None) -> dict:
    payload = payload or PATIENT_REGISTER
    response = await client.post("/patient/auth/register", json=payload)
    assert response.status_code == 201
    return payload


async def _register_doctor(client: AsyncClient) -> dict:
    response = await client.post("/doctor/auth/register", json=DOCTOR_REGISTER)
    assert response.status_code == 201
    return DOCTOR_REGISTER


async def _login_patient(client: AsyncClient) -> None:
    response = await client.post(
        "/patient/auth/login",
        json={"email": PATIENT_REGISTER["email"], "password": PATIENT_PASSWORD},
    )
    assert response.status_code == 200


async def _login_doctor(client: AsyncClient) -> None:
    response = await client.post(
        "/doctor/auth/login",
        json={"email": DOCTOR_REGISTER["email"], "password": DOCTOR_PASSWORD},
    )
    assert response.status_code == 200


async def _user_id(db_session, email: str):
    result = await db_session.execute(select(User).where(User.email == email))
    return result.scalar_one().id


async def _upload_png(client: AsyncClient, filename="xray.png"):
    return await client.post(
        "/patient/scans/upload",
        files={"file": (filename, _png_bytes(), "image/png")},
        data={"scanCategory": "Chest X-ray"},
    )


@pytest.mark.asyncio
async def test_upload_png_success_and_storage(
    client: AsyncClient, db_session, temp_storage: Path
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])

    response = await _upload_png(client)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "uploaded"
    assert data["processingStatus"] == "processed"
    assert data["resolution"] == "16x16"
    assert data["scanCategory"] == "Chest X-ray"
    assert data["imageUrl"].startswith("/patient/scans/")
    assert "storage_key" not in data
    assert str(temp_storage) not in response.text

    originals = list((temp_storage / "patients" / str(patient_id) / "scans").iterdir())
    processed = list((temp_storage / "patients" / str(patient_id) / "processed").iterdir())
    assert len(originals) == 1
    assert len(processed) == 1
    assert originals[0].read_bytes() == _png_bytes()
    assert processed[0].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    listed = await client.get("/patient/scans")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == data["id"]

    detail = await client.get(f"/patient/scans/{data['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == data["id"]


@pytest.mark.asyncio
async def test_upload_jpeg_success(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.jpg", _jpeg_bytes(), "image/jpeg")},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["processingStatus"] == "processed"
    assert data["resolution"] == "16x16"


@pytest.mark.asyncio
async def test_upload_rejects_unsupported_extension(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("notes.txt", _png_bytes(), "text/plain")},
    )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_extension_content_mismatch(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("image.jpg", _png_bytes(), "image/jpeg")},
    )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_corrupted_image(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("corrupted.png", b"\x89PNG\r\n\x1a\nnot-a-real-image", "image/png")},
    )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_empty_file(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_upload_rejects_oversized_file(
    client: AsyncClient, monkeypatch
):
    await _register_patient(client)
    monkeypatch.setattr(settings, "MAX_XRAY_SIZE_MB", 0)
    response = await _upload_png(client, filename="large.png")
    assert response.status_code == 413


@pytest.mark.asyncio
async def test_upload_rejects_non_dicom_dcm_extension(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("scan.dcm", b"not a dicom file", "application/dicom")},
    )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_corrupted_dicom(client: AsyncClient):
    await _register_patient(client)
    corrupted = b"\0" * 128 + b"DICM" + b"garbage" * 200
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("scan.dcm", corrupted, "application/dicom")},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_upload_dicom_success_and_secure_view(
    client: AsyncClient, db_session, temp_storage: Path
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    dicom = _dicom_bytes()

    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("scan.dcm", dicom, "application/dicom")},
        data={"scanCategory": "XR Chest"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["processingStatus"] == "processed"
    assert data["resolution"] == "8x8"

    processed = list((temp_storage / "patients" / str(patient_id) / "processed").iterdir())
    assert len(processed) == 1
    assert processed[0].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    view = await client.get(f"/patient/scans/{data['id']}/view")
    assert view.status_code == 200
    assert view.headers["content-type"].startswith("image/png")

    download = await client.get(f"/patient/scans/{data['id']}/download")
    assert download.status_code == 200
    assert download.content == dicom
    assert download.headers["content-type"] == "application/dicom"


@pytest.mark.asyncio
async def test_scan_list_and_detail_are_scoped_to_owner(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    uploaded = (await _upload_png(client)).json()

    await _register_patient(
        client,
        payload={
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.patient@example.com",
        },
    )

    assert (await client.get("/patient/scans")).json() == []
    assert (await client.get(f"/patient/scans/{uploaded['id']}")).status_code == 404
    assert (await client.get(f"/patient/scans/{uploaded['id']}/download")).status_code == 404
    assert (await client.get(f"/patient/scans/{uploaded['id']}/view")).status_code == 404

    await _login_patient(client)
    assert len((await client.get("/patient/scans")).json()) == 1


@pytest.mark.asyncio
async def test_doctor_can_access_scan_for_patient_with_case(
    client: AsyncClient, db_session
):
    from datetime import datetime, timezone
    from app.models.user import Case

    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    uploaded = (await _upload_png(client)).json()

    await _register_doctor(client)
    doctor_id = await _user_id(db_session, DOCTOR_REGISTER["email"])

    db_session.add(
        Case(
            patient_id=patient_id,
            doctor_id=doctor_id,
            scan_title="Chest X-ray",
            scan_category="xray",
            submitted_at=datetime.now(timezone.utc),
            status="pending_review",
        )
    )
    await db_session.commit()

    await _login_doctor(client)
    listed = await client.get(f"/doctor/scans?patientId={patient_id}")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == uploaded["id"]

    all_authorized = await client.get("/doctor/scans")
    assert all_authorized.status_code == 200
    assert len(all_authorized.json()) == 1

    detail = await client.get(f"/doctor/scans/{uploaded['id']}")
    assert detail.status_code == 200

    view = await client.get(f"/doctor/scans/{uploaded['id']}/view")
    assert view.status_code == 200
    assert view.headers["content-type"].startswith("image/png")

    download = await client.get(f"/doctor/scans/{uploaded['id']}/download")
    assert download.status_code == 200
    assert len(download.content) > 0


@pytest.mark.asyncio
async def test_doctor_cannot_access_unauthorized_scan(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    uploaded = (await _upload_png(client)).json()

    await _register_doctor(client)
    await _login_doctor(client)

    assert (await client.get(f"/doctor/scans?patientId={patient_id}")).status_code == 403
    assert (await client.get(f"/doctor/scans/{uploaded['id']}")).status_code == 403
    assert (await client.get(f"/doctor/scans/{uploaded['id']}/download")).status_code == 403


@pytest.mark.asyncio
async def test_scan_endpoints_require_authentication_and_patient_role(
    client: AsyncClient,
):
    await _register_patient(client)
    uploaded = (await _upload_png(client)).json()

    anonymous = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    async with anonymous:
        assert (await anonymous.get("/patient/scans")).status_code == 401
        assert (
            await anonymous.get(f"/patient/scans/{uploaded['id']}/download")
        ).status_code == 401

    await _register_doctor(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_upload_filename_path_traversal_is_sanitized(
    client: AsyncClient, db_session, temp_storage: Path
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])

    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("../../../../evil.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 201

    result = await db_session.execute(select(Scan))
    scan = result.scalar_one()
    assert ".." not in scan.storage_key
    assert ".." not in (scan.processed_storage_key or "")
    assert scan.storage_key.startswith(f"patients/{patient_id}/scans/")

    assert not (temp_storage.parent / "evil.png").exists()
    assert not (temp_storage.parent.parent / "evil.png").exists()


@pytest.mark.asyncio
async def test_patient_dashboard_includes_scans(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    uploaded = (await _upload_png(client)).json()

    response = await client.get("/patient/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert len(data["scans"]) == 1
    assert data["scans"][0]["id"] == uploaded["id"]
    assert data["scans"][0]["title"]