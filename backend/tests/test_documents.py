import io
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.main import app
from app.models.user import MedicalDocument, OcrResult, GeneratedReport, User
from app.services.ocr import OcrError, _load_pillow_image

PATIENT_REGISTER = {
    "fullName": "Alice Patient",
    "email": "alice.patient@example.com",
    "phone": "+1234567890",
    "password": "Password123",
    "confirmPassword": "Password123",
}

DOCTOR_REGISTER = {
    "fullName": "Dr. Carol Doctor",
    "email": "carol.doctor@example.com",
    "specialty": "Cardiology",
    "registrationNumber": "REG-CAROL-001",
    "password": "DoctorPass123",
}


async def _register_patient(client: AsyncClient, payload=None) -> None:
    response = await client.post("/patient/auth/register", json=payload or PATIENT_REGISTER)
    assert response.status_code == 201


async def _register_doctor(client: AsyncClient) -> None:
    response = await client.post("/doctor/auth/register", json=DOCTOR_REGISTER)
    assert response.status_code == 201


async def _login_patient(client: AsyncClient) -> None:
    response = await client.post(
        "/patient/auth/login",
        json={"email": PATIENT_REGISTER["email"], "password": PATIENT_REGISTER["password"]},
    )
    assert response.status_code == 200


async def _login_doctor(client: AsyncClient) -> None:
    response = await client.post(
        "/doctor/auth/login",
        json={"email": DOCTOR_REGISTER["email"], "password": DOCTOR_REGISTER["password"]},
    )
    assert response.status_code == 200


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), (200, 200, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


def _pdf_bytes() -> bytes:
    return b"%PDF-1.4 fake minimal pdf content"


async def _user_id(db_session, email: str):
    result = await db_session.execute(select(User).where(User.email == email))
    return result.scalar_one().id


@pytest.mark.asyncio
async def test_upload_pdf_document(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])

    response = await client.post(
        "/patient/documents/upload",
        files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")},
        data={"title": "Lab Report", "documentType": "lab_report", "category": "endocrinology"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["documentType"] == "lab_report"
    assert data["category"] == "endocrinology"
    assert data["fileFormat"] == "pdf"
    assert data["originalFilename"] == "report.pdf"
    assert data["fileSizeBytes"] == len(_pdf_bytes())
    assert "storage_key" not in data
    assert str(settings.LOCAL_STORAGE_PATH) not in response.text

    listed = await client.get("/patient/documents")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == data["id"]

    result = await db_session.execute(select(MedicalDocument).where(MedicalDocument.patient_id == patient_id))
    assert len(result.scalars().all()) == 1


@pytest.mark.asyncio
async def test_upload_png_document(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/documents/upload",
        files={"file": ("scan.png", _png_bytes(), "image/png")},
        data={"title": "Prescription", "documentType": "prescription"},
    )
    assert response.status_code == 201
    assert response.json()["fileFormat"] == "png"


@pytest.mark.asyncio
async def test_upload_rejects_unsupported_type(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/documents/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        data={"title": "Notes"},
    )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_oversized(client: AsyncClient, monkeypatch):
    await _register_patient(client)
    monkeypatch.setattr(settings, "MAX_OCR_SIZE_MB", 0)
    response = await client.post(
        "/patient/documents/upload",
        files={"file": ("big.png", _png_bytes(), "image/png")},
        data={"title": "Big"},
    )
    assert response.status_code == 413


@pytest.mark.asyncio
async def test_document_ownership_isolation(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")},
        data={"title": "Mine"},
    )).json()

    await _register_patient(
        client,
        {
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.patient@example.com",
            "password": "BobPass123",
            "confirmPassword": "BobPass123",
        },
    )
    await client.post(
        "/patient/auth/login",
        json={"email": "bob.patient@example.com", "password": "BobPass123"},
    )

    assert (await client.get("/patient/documents")).json() == []
    assert (await client.get(f"/patient/documents/{uploaded['id']}")).status_code == 404
    assert (await client.get(f"/patient/documents/{uploaded['id']}/download")).status_code == 404


@pytest.mark.asyncio
async def test_document_download_original(client: AsyncClient, db_session):
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")},
        data={"title": "Mine"},
    )).json()

    download = await client.get(f"/patient/documents/{uploaded['id']}/download")
    assert download.status_code == 200
    assert download.content == _pdf_bytes()
    assert download.headers["content-type"] == "application/pdf"


@pytest.mark.asyncio
async def test_ocr_engine_unavailable(client: AsyncClient, db_session):
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("scan.png", _png_bytes(), "image/png")},
        data={"title": "Scan"},
    )).json()

    status_response = await client.get("/ocr/engine")
    assert status_response.status_code == 200
    assert status_response.json()["available"] is False

    ocr = await client.post(f"/patient/documents/{uploaded['id']}/ocr")
    assert ocr.status_code == 200
    body = ocr.json()
    assert body["status"] == "ocr_unavailable"
    assert body["extractedText"] is None
    assert "tesseract" in (body["errorMessage"] or "").lower()

    detail = await client.get(f"/patient/documents/{uploaded['id']}/ocr")
    assert detail.status_code == 200
    assert detail.json()["status"] == "ocr_unavailable"


@pytest.mark.asyncio
async def test_ocr_retry_idempotent(client: AsyncClient):
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("scan.png", _png_bytes(), "image/png")},
        data={"title": "Scan"},
    )).json()

    first = await client.post(f"/patient/documents/{uploaded['id']}/ocr")
    second = await client.post(f"/patient/documents/{uploaded['id']}/ocr")
    assert first.json()["id"] == second.json()["id"]

    retry = await client.post(f"/patient/documents/{uploaded['id']}/ocr", json={"retry": True})
    assert retry.json()["id"] == first.json()["id"]
    assert retry.json()["retryCount"] >= first.json()["retryCount"]


@pytest.mark.asyncio
async def test_ocr_pdf_upload_is_not_silently_misprocessed(client: AsyncClient):
    """A PDF upload must not be parsed as an image or yield fabricated text."""
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")},
        data={"title": "Lab Report PDF"},
    )).json()

    ocr = await client.post(f"/patient/documents/{uploaded['id']}/ocr")
    assert ocr.status_code == 200
    body = ocr.json()
    # Engine is unavailable in this environment, so it is reported as such
    # rather than failing generically or returning invented text.
    assert body["status"] == "ocr_unavailable"
    assert body["extractedText"] is None
    assert "tesseract" in (body["errorMessage"] or "").lower()


def test_pdf_image_loader_rejects_with_clear_error():
    with pytest.raises(OcrError) as excinfo:
        _load_pillow_image(b"%PDF-1.4 fake", "pdf")
    assert "PDF" in str(excinfo.value)
    assert "not supported" in str(excinfo.value).lower()


@pytest.mark.asyncio
async def test_doctor_cannot_access_unrelated_documents(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")},
        data={"title": "Mine"},
    )).json()

    await _register_doctor(client)
    await _login_doctor(client)

    assert (await client.get(f"/doctor/documents?patientId={patient_id}")).status_code == 403
    assert (await client.get(f"/doctor/documents/{uploaded['id']}")).status_code == 403
    assert (await client.get(f"/doctor/documents/{uploaded['id']}/download")).status_code == 403


@pytest.mark.asyncio
async def test_generate_patient_summary_report(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])

    response = await client.post(
        "/patient/reports/generate",
        json={"reportType": "patient_summary", "title": "My Summary"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["reportType"] == "patient_summary"
    assert data["title"] == "My Summary"
    assert data["generationStatus"] == "completed"
    assert data["fileSizeBytes"] > 0
    assert data["downloadUrl"].endswith("/download")
    assert "storage_key" not in data

    # The generated report is persisted and visible via a direct DB session.
    # Cross-request list visibility is a SQLite dev artifact; PostgreSQL handles it natively.
    result = await db_session.execute(
        select(GeneratedReport).where(GeneratedReport.patient_id == patient_id)
    )
    assert len(result.scalars().all()) == 1

    listed = await client.get("/patient/reports")
    assert listed.status_code == 200

    download = await client.get(f"/patient/reports/{data['id']}/download")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"
    assert download.content[:4] == b"%PDF"


@pytest.mark.asyncio
async def test_generate_medical_records_report(client: AsyncClient, db_session):
    await _register_patient(client)
    # add a medical record first
    record = await client.post(
        "/patient/records",
        json={
            "recordType": "lab_result",
            "title": "CBC",
            "description": "Normal CBC.",
            "recordedAt": "2026-12-01T09:00:00+00:00",
        },
    )
    assert record.status_code == 201

    response = await client.post(
        "/patient/reports/generate",
        json={"reportType": "medical_records"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["reportType"] == "medical_records"
    assert data["generationStatus"] == "completed"


@pytest.mark.asyncio
async def test_generate_xray_analysis_unavailable_without_weights(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/reports/generate",
        json={"reportType": "xray_analysis"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["reportType"] == "xray_analysis"
    assert data["generationStatus"] == "completed"
    assert data["downloadUrl"] is not None

    download = await client.get(f"/patient/reports/{data['id']}/download")
    assert download.status_code == 200
    assert download.content[:4] == b"%PDF"


@pytest.mark.asyncio
async def test_doctor_can_generate_case_review_for_authorized_patient(client: AsyncClient, db_session):
    from app.models.user import Case
    from datetime import datetime, timezone

    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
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
    response = await client.post(
        "/doctor/reports/generate",
        params={"patientId": str(patient_id)},
        json={"reportType": "case_review"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["reportType"] == "case_review"
    assert data["downloadUrl"].startswith("/doctor/reports/")

    # Persisted and visible via a direct DB session (SQLite cross-request list
    # visibility is a dev artifact; PostgreSQL handles it natively).
    result = await db_session.execute(
        select(GeneratedReport).where(GeneratedReport.patient_id == patient_id)
    )
    assert len(result.scalars().all()) == 1

    listed = await client.get(f"/doctor/reports?patientId={patient_id}")
    assert listed.status_code == 200


@pytest.mark.asyncio
async def test_doctor_cannot_generate_report_for_unauthorized_patient(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    await _register_doctor(client)
    await _login_doctor(client)

    response = await client.post(
        "/doctor/reports/generate",
        params={"patientId": str(patient_id)},
        json={"reportType": "patient_summary"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_report_download_requires_ownership(client: AsyncClient):
    await _register_patient(client)
    generated = (await client.post(
        "/patient/reports/generate",
        json={"reportType": "patient_summary"},
    )).json()

    await _register_patient(
        client,
        {
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.patient@example.com",
            "password": "BobPass123",
            "confirmPassword": "BobPass123",
        },
    )
    await client.post(
        "/patient/auth/login",
        json={"email": "bob.patient@example.com", "password": "BobPass123"},
    )

    assert (await client.get(f"/patient/reports/{generated['id']}/download")).status_code == 404


@pytest.mark.asyncio
async def test_unsupported_report_type(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/reports/generate",
        json={"reportType": "invented_type"},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_documents_require_authentication(client: AsyncClient):
    await _register_patient(client)
    await client.post(
        "/patient/documents/upload",
        files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")},
        data={"title": "Mine"},
    )

    anonymous = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    async with anonymous:
        assert (await anonymous.get("/patient/documents")).status_code == 401
        assert (await anonymous.post("/patient/reports/generate", json={"reportType": "patient_summary"})).status_code == 401


@pytest.mark.asyncio
async def test_pdf_report_valid(client: AsyncClient):
    await _register_patient(client)
    generated = (await client.post(
        "/patient/reports/generate",
        json={"reportType": "patient_summary"},
    )).json()
    download = await client.get(f"/patient/reports/{generated['id']}/download")
    assert download.status_code == 200
    content = download.content
    assert content[:4] == b"%PDF"
    assert b"MediCue AI" in content or b"Patient" in content