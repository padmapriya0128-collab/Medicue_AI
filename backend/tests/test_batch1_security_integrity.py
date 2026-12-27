import io
import uuid
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Appointment, GeneratedReport, MedicalReport, Scan, User
from app.services.storage import get_storage


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("L", (64, 64), color=128).save(buf, format="PNG")
    return buf.getvalue()


async def _register_patient(client: AsyncClient, email: str = "b1_patient@example.com"):
    response = await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Batch One Patient",
            "email": email,
            "phone": "9876543210",
            "password": "StrongPassword!1",
            "confirmPassword": "StrongPassword!1",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _login_patient(client: AsyncClient, email: str = "b1_patient@example.com"):
    response = await client.post(
        "/patient/auth/login",
        json={"email": email, "password": "StrongPassword!1"},
    )
    assert response.status_code == 200, response.text


async def _register_doctor(client: AsyncClient, email: str = "b1_doctor@example.com"):
    response = await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr Batch One",
            "email": email,
            "phone": "9123456780",
            "specialty": "Pulmonology",
            "registrationNumber": f"LIC-{uuid.uuid4().hex[:8]}",
            "password": "StrongPassword!1",
            "confirmPassword": "StrongPassword!1",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _login_doctor(client: AsyncClient, email: str = "b1_doctor@example.com"):
    response = await client.post(
        "/doctor/auth/login",
        json={"email": email, "password": "StrongPassword!1"},
    )
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_patient_login_rejects_get_method(client: AsyncClient):
    """Credentials must never be accepted via GET query parameters."""
    response = await client.get(
        "/patient/auth/login",
        params={"email": "user@example.com", "password": "secret"},
    )
    assert response.status_code == 405


@pytest.mark.asyncio
async def test_ocr_and_knowledge_endpoints_require_auth(client: AsyncClient):
    """GET /ocr/engine and GET /knowledge/documents* must reject unauthenticated callers."""
    assert (await client.get("/ocr/engine")).status_code == 401
    assert (await client.get("/knowledge/documents")).status_code == 401
    assert (
        await client.get(f"/knowledge/documents/{uuid.uuid4()}")
    ).status_code == 401

    # Patient can access
    await _register_patient(client)
    await _login_patient(client)
    assert (await client.get("/ocr/engine")).status_code == 200
    assert (await client.get("/knowledge/documents")).status_code == 200

    # Doctor can access
    await client.post("/patient/auth/logout")
    await _register_doctor(client)
    await _login_doctor(client)
    assert (await client.get("/ocr/engine")).status_code == 200
    assert (await client.get("/knowledge/documents")).status_code == 200


@pytest.mark.asyncio
async def test_report_detail_supports_generated_and_legacy_reports(
    client: AsyncClient,
):
    """GET /patient/reports/{id} and /doctor/reports/{id} resolve both report types with ownership checks."""
    await _register_patient(client, "r_p1@example.com")
    await _login_patient(client, "r_p1@example.com")

    # Generate a real patient PDF report via existing endpoint
    gen_resp = await client.post(
        "/patient/reports/generate",
        json={"reportType": "patient_summary", "title": "Summary PDF"},
    )
    assert gen_resp.status_code == 201, gen_resp.text
    generated_id = gen_resp.json()["id"]

    # Patient owner can fetch GeneratedReport detail
    detail_resp = await client.get(f"/patient/reports/{generated_id}")
    assert detail_resp.status_code == 200, detail_resp.text
    detail = detail_resp.json()
    assert detail["id"] == generated_id
    assert detail["title"] == "Summary PDF"
    assert detail["reportType"] == "patient_summary"
    assert detail["downloadUrl"] == f"/patient/reports/{generated_id}/download"
    assert detail["generationStatus"] == "completed"

    # PDF download endpoint works
    pdf_resp = await client.get(detail["downloadUrl"])
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")

    # Different patient cannot view this GeneratedReport
    await client.post("/patient/auth/logout")
    await _register_patient(client, "r_p2@example.com")
    await _login_patient(client, "r_p2@example.com")
    assert (await client.get(f"/patient/reports/{generated_id}")).status_code == 404

    # Unauthorized doctor (no appointment/case with r_p1) gets 403
    await client.post("/patient/auth/logout")
    await _register_doctor(client, "r_doc@example.com")
    await _login_doctor(client, "r_doc@example.com")
    assert (await client.get(f"/doctor/reports/{generated_id}")).status_code == 403


@pytest.mark.asyncio
async def test_legacy_medical_report_detail_still_works(
    client: AsyncClient, db_session: AsyncSession
):
    """Legacy MedicalReport lookup continues to work for patient owner."""
    await _register_patient(client, "legacy_p@example.com")
    await _login_patient(client, "legacy_p@example.com")

    from sqlalchemy import select

    user = (
        await db_session.execute(
            select(User).where(User.email == "legacy_p@example.com")
        )
    ).scalar_one()

    legacy = MedicalReport(
        id=uuid.uuid4(),
        patient_id=user.id,
        title="Legacy Doctor Verified Report",
        source_type="doctor_verified",
        status="verified",
        summary="Legacy summary text",
        key_findings=["Clear lungs"],
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(legacy)
    await db_session.commit()

    resp = await client.get(f"/patient/reports/{legacy.id}")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == str(legacy.id)
    assert body["sourceType"] == "doctor_verified"
    assert body["status"] == "verified"
    assert body["keyFindings"] == ["Clear lungs"]


@pytest.mark.asyncio
async def test_missing_scan_file_returns_404_not_500(
    client: AsyncClient, db_session: AsyncSession
):
    """Independent doctor scan or patient scan with missing file on disk returns 404 safely."""
    await _register_doctor(client, "scan_doc@example.com")
    await _login_doctor(client, "scan_doc@example.com")

    from sqlalchemy import select

    doctor = (
        await db_session.execute(
            select(User).where(User.email == "scan_doc@example.com")
        )
    ).scalar_one()

    # Record pointing to missing files on disk (mirrors independent doctor upload state)
    scan = Scan(
        id=uuid.uuid4(),
        patient_id=None,
        uploaded_by_id=doctor.id,
        title="Missing File Independent Scan",
        scan_category="chest-xray",
        original_filename="missing.png",
        storage_key=f"doctors/{doctor.id}/scans/does-not-exist.png",
        processed_storage_key=f"doctors/{doctor.id}/processed/does-not-exist.png",
        file_format="png",
        mime_type="image/png",
        file_size_bytes=1024,
        width=100,
        height=100,
        processing_status="processed",
    )
    db_session.add(scan)
    await db_session.commit()

    view_resp = await client.get(f"/doctor/scans/{scan.id}/view")
    assert view_resp.status_code == 404
    assert "unavailable" in view_resp.json()["detail"].lower()

    download_resp = await client.get(f"/doctor/scans/{scan.id}/download")
    assert download_resp.status_code == 404
    assert "unavailable" in download_resp.json()["detail"].lower()
