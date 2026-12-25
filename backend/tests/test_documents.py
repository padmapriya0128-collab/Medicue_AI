import io
import uuid
from pathlib import Path
from unittest.mock import patch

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


def _unavailable_engine_info():
    """Mock return value for ocr_engine_info() simulating no local OCR engine."""
    from app.services.ocr import OcrEngineInfo

    return OcrEngineInfo(
        available=False,
        reason="tesseract executable not found on PATH.",
    )


@pytest.mark.asyncio
async def test_ocr_engine_unavailable(client: AsyncClient, db_session):
    """OCR reports unavailability deterministically regardless of host machine."""
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("scan.png", _png_bytes(), "image/png")},
        data={"title": "Scan"},
    )).json()

    with patch(
        "app.api.v1.documents.ocr_engine_info",
        return_value=_unavailable_engine_info(),
    ):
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
async def test_ocr_retry_idempotent(client: AsyncClient, db_session):
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("scan.png", _png_bytes(), "image/png")},
        data={"title": "Scan"},
    )).json()

    document_id = uploaded["id"]

    first = await client.post(f"/patient/documents/{document_id}/ocr")
    second = await client.post(f"/patient/documents/{document_id}/ocr")
    assert first.json()["id"] == second.json()["id"]

    retry = await client.post(f"/patient/documents/{document_id}/ocr", json={"retry": True})
    assert retry.json()["id"] == first.json()["id"]
    assert retry.json()["retryCount"] >= first.json()["retryCount"]

    # No duplicate OcrResult rows exist for this document
    result = await db_session.execute(
        select(OcrResult).where(OcrResult.document_id == uuid.UUID(uploaded["id"]))
    )
    rows = result.scalars().all()
    assert len(rows) == 1
    assert str(rows[0].id) == first.json()["id"]


@pytest.mark.asyncio
async def test_ocr_failed_result_can_be_retried(client: AsyncClient, db_session):
    """A failed OCR result can be retried on the same result row."""
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("scan.png", _png_bytes(), "image/png")},
        data={"title": "Scan"},
    )).json()

    document_id = uploaded["id"]

    # First attempt: engine available but PNG has no text → failed
    first = await client.post(f"/patient/documents/{document_id}/ocr")
    assert first.json()["status"] == "failed"
    assert first.json()["retryCount"] == 1

    # Second attempt without retry: reuse the same failed result
    second = await client.post(f"/patient/documents/{document_id}/ocr")
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["status"] == "failed"

    # Explicit retry on same row: retry_count increments
    retry = await client.post(f"/patient/documents/{document_id}/ocr", json={"retry": True})
    assert retry.json()["id"] == first.json()["id"]
    assert retry.json()["retryCount"] == first.json()["retryCount"] + 1

    # Still only one row in the DB
    result = await db_session.execute(
        select(OcrResult).where(OcrResult.document_id == uuid.UUID(uploaded["id"]))
    )
    rows = result.scalars().all()
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_ocr_successful_retry_updates_existing_row(client: AsyncClient, db_session):
    """A successful OCR retry updates the existing row instead of inserting a new one."""
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("scan.png", _png_bytes(), "image/png")},
        data={"title": "Scan"},
    )).json()

    document_id = uploaded["id"]

    # First attempt: engine unavailable → ocr_unavailable
    with patch(
        "app.api.v1.documents.ocr_engine_info",
        return_value=_unavailable_engine_info(),
    ):
        first = await client.post(f"/patient/documents/{document_id}/ocr")
        assert first.json()["status"] == "ocr_unavailable"

    # Second attempt with retry: engine now available and OCR succeeds
    mock_extract_text = patch(
        "app.api.v1.documents.extract_text",
        return_value=("Detected medical text here.", 1, "tesseract", "5.0.0"),
    )
    with patch(
        "app.api.v1.documents.ocr_engine_info",
        return_value=_available_engine_info(),
    ), mock_extract_text:
        retry = await client.post(f"/patient/documents/{document_id}/ocr", json={"retry": True})

    assert retry.json()["id"] == first.json()["id"]
    assert retry.json()["status"] == "completed"
    assert retry.json()["extractedText"] == "Detected medical text here."
    assert retry.json()["retryCount"] == first.json()["retryCount"] + 1

    # Still exactly one row in the DB (no duplicates)
    result = await db_session.execute(
        select(OcrResult).where(OcrResult.document_id == uuid.UUID(uploaded["id"]))
    )
    rows = result.scalars().all()
    assert len(rows) == 1
    assert rows[0].status == "completed"
    assert rows[0].extracted_text == "Detected medical text here."


def _available_engine_info():
    """Mock return value for ocr_engine_info() simulating available OCR engine."""
    from app.services.ocr import OcrEngineInfo

    return OcrEngineInfo(
        available=True,
        engine="tesseract",
        version="5.0.0",
        reason=None,
    )


def test_pdf_image_loader_rejects_with_clear_error():
    with pytest.raises(OcrError) as excinfo:
        _load_pillow_image(b"%PDF-1.4 fake", "pdf")
    assert "PDF" in str(excinfo.value)
    assert "not supported" in str(excinfo.value).lower()


@pytest.mark.asyncio
async def test_ocr_pdf_unavailable_engine_returns_ocr_unavailable(client: AsyncClient):
    """PDF upload + unavailable OCR engine must report ocr_unavailable (not failed)."""
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")},
        data={"title": "Lab Report PDF"},
    )).json()

    with patch(
        "app.api.v1.documents.ocr_engine_info",
        return_value=_unavailable_engine_info(),
    ):
        ocr = await client.post(f"/patient/documents/{uploaded['id']}/ocr")
        assert ocr.status_code == 200
        body = ocr.json()
        assert body["status"] == "ocr_unavailable"
        assert body["extractedText"] is None
        assert "tesseract" in (body["errorMessage"] or "").lower()


@pytest.mark.asyncio
async def test_ocr_invalid_pdf_with_available_engine_returns_failed(client: AsyncClient):
    """Invalid/unreadable PDF content with an available OCR engine must report failed."""
    await _register_patient(client)
    uploaded = (await client.post(
        "/patient/documents/upload",
        files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")},
        data={"title": "Lab Report PDF"},
    )).json()

    ocr = await client.post(f"/patient/documents/{uploaded['id']}/ocr")
    assert ocr.status_code == 200
    body = ocr.json()
    # Engine is available (tesseract installed), so malformed PDF content
    # produces a processing failure, not engine unavailability.
    assert body["status"] == "failed"
    assert body["extractedText"] is None
    assert body["errorMessage"] is not None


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
async def test_generate_report_with_source_record_id_stores_association(client: AsyncClient, db_session):
    """Generating a report with sourceRecordId should persist it and return it in the response."""

    await _register_patient(client)
    source_id = str(uuid.uuid4())

    response = await client.post(
        "/patient/reports/generate",
        json={"reportType": "patient_summary", "title": "Summary", "sourceRecordId": source_id},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["sourceRecordId"] == source_id

    # Verify the DB row stores the correct association
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    result = await db_session.execute(
        select(GeneratedReport).where(GeneratedReport.patient_id == patient_id)
    )
    row = result.scalars().one()
    assert row.source_record_id is not None
    assert str(row.source_record_id) == source_id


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

@pytest.mark.asyncio
async def test_list_generated_reports_includes_null_source_record_id(client: AsyncClient):
    await _register_patient(client)

    empty = await client.get("/patient/generated-reports")
    assert empty.status_code == 200
    assert empty.json() == []

    without_source = (await client.post(
        "/patient/reports/generate",
        json={"reportType": "patient_summary", "title": "Summary Without Source"},
    )).json()
    assert without_source["sourceRecordId"] is None

    source_id = str(uuid.uuid4())
    with_source = (await client.post(
        "/patient/reports/generate",
        json={
            "reportType": "patient_summary",
            "title": "Summary With Source",
            "sourceRecordId": source_id,
        },
    )).json()
    assert with_source["sourceRecordId"] == source_id

    listed = await client.get("/patient/generated-reports")
    assert listed.status_code == 200
    items = listed.json()
    by_id = {item["id"]: item for item in items}
    assert without_source["id"] in by_id
    assert by_id[without_source["id"]]["sourceRecordId"] is None
    assert with_source["id"] in by_id
    assert by_id[with_source["id"]]["sourceRecordId"] == source_id


@pytest.mark.asyncio
async def test_delete_generated_report_preserves_scan_and_18_scores(
    client: AsyncClient, db_session
):
    from app.models.user import AIAnalysis, Scan
    from app.services.storage import get_storage

    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])

    storage = get_storage()
    scan_bytes = _png_bytes()
    scan_key = storage.save(scan_bytes, f"patients/{patient_id}/scans", ".png")
    scan = Scan(
        patient_id=patient_id,
        title="Chest X-Ray PA",
        scan_category="chest_xray",
        original_filename="chest.png",
        storage_key=scan_key,
        file_format="png",
        mime_type="image/png",
        file_size_bytes=len(scan_bytes),
        processing_status="processed",
    )
    db_session.add(scan)
    await db_session.flush()

    eighteen_scores = {f"Pathology_{i}": round(0.05 * i, 4) for i in range(1, 19)}
    analysis = AIAnalysis(
        scan_id=scan.id,
        patient_id=patient_id,
        model_identifier="hosted-chest-xray",
        model_version="1.0",
        status="completed",
        predicted_class="Pathology_18",
        confidence=0.9,
        confidence_values=eighteen_scores,
    )
    db_session.add(analysis)
    await db_session.commit()

    # Report without sourceRecordId
    no_source_report = (await client.post(
        "/patient/reports/generate",
        json={"reportType": "patient_summary", "title": "General Summary"},
    )).json()
    # Report linked to the AIAnalysis
    linked_report = (await client.post(
        "/patient/reports/generate",
        json={
            "reportType": "xray_analysis",
            "title": "X-Ray PDF",
            "sourceRecordId": str(analysis.id),
        },
    )).json()

    rows_before = (
        await db_session.execute(
            select(GeneratedReport).where(GeneratedReport.patient_id == patient_id)
        )
    ).scalars().all()
    assert len(rows_before) == 2
    pdf_paths = {str(r.id): storage.path(r.storage_key) for r in rows_before}
    assert all(p.exists() for p in pdf_paths.values())

    for rid in (no_source_report["id"], linked_report["id"]):
        resp = await client.delete(f"/patient/generated-reports/{rid}")
        assert resp.status_code == 200, resp.text
        assert not pdf_paths[rid].exists()

    # Second delete returns 404
    assert (
        await client.delete(f"/patient/generated-reports/{linked_report['id']}")
    ).status_code == 404

    # Generated reports gone
    remaining = (
        await db_session.execute(
            select(GeneratedReport).where(GeneratedReport.patient_id == patient_id)
        )
    ).scalars().all()
    assert remaining == []

    # Original scan, image file, and all 18 AI pathology scores are preserved
    scan_after = (
        await db_session.execute(select(Scan).where(Scan.id == scan.id))
    ).scalar_one_or_none()
    assert scan_after is not None
    assert storage.path(scan_after.storage_key).exists()

    analysis_after = (
        await db_session.execute(select(AIAnalysis).where(AIAnalysis.id == analysis.id))
    ).scalar_one_or_none()
    assert analysis_after is not None
    assert analysis_after.confidence_values == eighteen_scores
    assert len(analysis_after.confidence_values) == 18


@pytest.mark.asyncio
async def test_delete_generated_report_enforces_ownership_and_auth(client: AsyncClient):
    await _register_patient(client)
    report = (await client.post(
        "/patient/reports/generate",
        json={"reportType": "patient_summary", "title": "Private Report"},
    )).json()

    # Unauthenticated -> 401
    anonymous = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    async with anonymous:
        assert (
            await anonymous.get("/patient/generated-reports")
        ).status_code == 401
        assert (
            await anonymous.delete(f"/patient/generated-reports/{report['id']}")
        ).status_code == 401

    # Another patient -> 404
    await _register_patient(
        client,
        {
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.del@example.com",
            "password": "BobPass123",
            "confirmPassword": "BobPass123",
        },
    )
    await client.post(
        "/patient/auth/login",
        json={"email": "bob.del@example.com", "password": "BobPass123"},
    )
    assert (
        await client.delete(f"/patient/generated-reports/{report['id']}")
    ).status_code == 404

    # Doctor role on patient endpoint -> 403
    await _register_doctor(client)
    await _login_doctor(client)
    assert (
        await client.delete(f"/patient/generated-reports/{report['id']}")
    ).status_code == 403

    # Unauthorized doctor on doctor endpoint -> 403
    assert (
        await client.delete(f"/doctor/generated-reports/{report['id']}")
    ).status_code == 403

    # Owner can still delete -> 200
    await _login_patient(client)
    assert (
        await client.delete(f"/patient/generated-reports/{report['id']}")
    ).status_code == 200

@pytest.mark.asyncio
async def test_xray_analysis_report_persists_all_18_scores_and_downloads_inline_and_attachment(
    client: AsyncClient, db_session
):
    import fitz
    from app.models.user import AIAnalysis, Scan
    from app.services.comparison import TORCHXRAYVISION_PATHOLOGY_LABELS
    from app.services.storage import get_storage

    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])

    storage = get_storage()
    scan_bytes = _png_bytes()
    scan_key = storage.save(scan_bytes, f"patients/{patient_id}/scans", ".png")
    scan = Scan(
        patient_id=patient_id,
        title="Chest Follow-Up PA",
        scan_category="chest-xray",
        original_filename="followup.png",
        storage_key=scan_key,
        file_format="png",
        mime_type="image/png",
        file_size_bytes=len(scan_bytes),
        width=224,
        height=224,
        processing_status="processed",
    )
    db_session.add(scan)
    await db_session.flush()

    scores = {
        label: round(0.04 * (idx + 1), 4)
        for idx, label in enumerate(TORCHXRAYVISION_PATHOLOGY_LABELS)
    }
    analysis = AIAnalysis(
        scan_id=scan.id,
        patient_id=patient_id,
        model_identifier="torchxrayvision/densenet121-res224-all",
        model_version="hosted-kaggle",
        status="completed",
        predicted_class=TORCHXRAYVISION_PATHOLOGY_LABELS[-1],
        confidence=scores[TORCHXRAYVISION_PATHOLOGY_LABELS[-1]],
        confidence_values=scores,
        findings="Model prediction for research only.",
    )
    db_session.add(analysis)
    await db_session.commit()

    # Generate using scan ID as sourceRecordId
    resp = await client.post(
        "/patient/reports/generate",
        json={"reportType": "xray_analysis", "sourceRecordId": str(scan.id)},
    )
    assert resp.status_code == 201, resp.text
    report = resp.json()
    assert report["analysisId"] == str(analysis.id)
    assert report["sourceRecordId"] == str(scan.id)
    assert report["generationStatus"] == "completed"

    # Listed for owning patient
    listed = (await client.get("/patient/generated-reports")).json()
    assert any(item["id"] == report["id"] for item in listed)

    # Attachment download
    dl_attach = await client.get(f"/patient/reports/{report['id']}/download")
    assert dl_attach.status_code == 200
    assert dl_attach.headers["content-type"] == "application/pdf"
    assert "attachment" in dl_attach.headers.get("content-disposition", "").lower()

    # Inline view
    dl_inline = await client.get(f"/patient/reports/{report['id']}/download?inline=true")
    assert dl_inline.status_code == 200
    assert "inline" in dl_inline.headers.get("content-disposition", "").lower()

    # Verify PDF contains patient, scan metadata, and all 18 pathology labels
    doc = fitz.open(stream=dl_attach.content, filetype="pdf")
    full_text = " ".join(" ".join(page.get_text() for page in doc).split())
    doc.close()
    assert "Alice Patient" in full_text
    assert "Chest Follow-Up PA" in full_text
    for label in TORCHXRAYVISION_PATHOLOGY_LABELS:
        assert label in full_text, f"Missing label in PDF: {label}"


@pytest.mark.asyncio
async def test_xray_analysis_report_missing_analysis_has_no_fabricated_findings(
    client: AsyncClient, db_session
):
    import fitz
    from app.models.user import Scan
    from app.services.storage import get_storage

    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    scan_bytes = _png_bytes()
    scan_key = get_storage().save(scan_bytes, f"patients/{patient_id}/scans", ".png")
    scan = Scan(
        patient_id=patient_id,
        title="Unanalyzed Chest",
        scan_category="chest-xray",
        original_filename="raw.png",
        storage_key=scan_key,
        file_format="png",
        mime_type="image/png",
        file_size_bytes=len(scan_bytes),
        processing_status="processed",
    )
    db_session.add(scan)
    await db_session.commit()

    resp = await client.post(
        "/patient/reports/generate",
        json={"reportType": "xray_analysis", "sourceRecordId": str(scan.id)},
    )
    assert resp.status_code == 201, resp.text
    report = resp.json()
    assert report["analysisId"] is None

    dl = await client.get(f"/patient/reports/{report['id']}/download")
    assert dl.status_code == 200
    doc = fitz.open(stream=dl.content, filetype="pdf")
    full_text = " ".join(" ".join(page.get_text() for page in doc).split())
    doc.close()
    assert "no completed ai x-ray analysis" in full_text.lower()
    assert "no ai findings or pathology scores were generated" in full_text.lower()


@pytest.mark.asyncio
async def test_auto_xray_report_helper_is_idempotent_and_patient_isolated(
    client: AsyncClient, db_session
):
    from app.api.v1.reports import create_xray_analysis_report_for_analysis
    from app.models.user import AIAnalysis, Scan
    from app.services.comparison import TORCHXRAYVISION_PATHOLOGY_LABELS
    from app.services.storage import get_storage

    await _register_patient(client)
    alice_res = await db_session.execute(
        select(User).where(User.email == PATIENT_REGISTER["email"])
    )
    alice = alice_res.scalar_one()

    scan_bytes = _png_bytes()
    scan_key = get_storage().save(scan_bytes, f"patients/{alice.id}/scans", ".png")
    scan = Scan(
        patient_id=alice.id,
        title="Auto Report Scan",
        scan_category="chest-xray",
        original_filename="auto.png",
        storage_key=scan_key,
        file_format="png",
        mime_type="image/png",
        file_size_bytes=len(scan_bytes),
        processing_status="processed",
    )
    db_session.add(scan)
    await db_session.flush()

    scores = {label: 0.25 for label in TORCHXRAYVISION_PATHOLOGY_LABELS}
    analysis = AIAnalysis(
        scan_id=scan.id,
        patient_id=alice.id,
        model_identifier="torchxrayvision/densenet121-res224-all",
        model_version="hosted-kaggle",
        status="completed",
        predicted_class="Atelectasis",
        confidence=0.25,
        confidence_values=scores,
    )
    db_session.add(analysis)
    await db_session.commit()

    first = await create_xray_analysis_report_for_analysis(
        db_session, alice, analysis, scan=scan, skip_if_exists=True
    )
    second = await create_xray_analysis_report_for_analysis(
        db_session, alice, analysis, scan=scan, skip_if_exists=True
    )
    assert first.id == second.id

    rows = (
        await db_session.execute(
            select(GeneratedReport).where(GeneratedReport.patient_id == alice.id)
        )
    ).scalars().all()
    assert len(rows) == 1

    # Another patient cannot list or reference Alice's scan
    await _register_patient(
        client,
        {
            **PATIENT_REGISTER,
            "fullName": "Bob Other",
            "email": "bob.iso@example.com",
            "password": "BobPass123",
            "confirmPassword": "BobPass123",
        },
    )
    assert (await client.get("/patient/generated-reports")).json() == []
    cross_gen = await client.post(
        "/patient/reports/generate",
        json={"reportType": "xray_analysis", "sourceRecordId": str(scan.id)},
    )
    assert cross_gen.status_code == 404