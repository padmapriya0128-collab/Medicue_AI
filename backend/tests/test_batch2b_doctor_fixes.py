import uuid
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import (
    AIAnalysis,
    Case,
    GeneratedReport,
    MedicalReport,
    Scan,
    User,
)


async def _register_patient(client: AsyncClient, email: str):
    resp = await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Batch 2B Patient",
            "email": email,
            "phone": "9876543210",
            "password": "StrongPassword!1",
            "confirmPassword": "StrongPassword!1",
        },
    )
    assert resp.status_code == 201, resp.text


async def _register_doctor(client: AsyncClient, email: str):
    resp = await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr Batch 2B",
            "email": email,
            "phone": "9123456780",
            "specialty": "Pulmonology",
            "registrationNumber": f"LIC-{uuid.uuid4().hex[:8]}",
            "password": "StrongPassword!1",
            "confirmPassword": "StrongPassword!1",
        },
    )
    assert resp.status_code == 201, resp.text


async def _login_doctor(client: AsyncClient, email: str):
    resp = await client.post(
        "/doctor/auth/login",
        json={"email": email, "password": "StrongPassword!1"},
    )
    assert resp.status_code == 200, resp.text


@pytest.mark.asyncio
async def test_case_detail_populates_real_findings_scans_and_reports(
    client: AsyncClient, db_session: AsyncSession
):
    """Case details must return actual stored AI findings, scans, and both report types."""
    await _register_patient(client, "b2b_p@example.com")
    await _register_doctor(client, "b2b_d@example.com")
    await _login_doctor(client, "b2b_d@example.com")

    patient = (
        await db_session.execute(
            select(User).where(User.email == "b2b_p@example.com")
        )
    ).scalar_one()
    doctor = (
        await db_session.execute(
            select(User).where(User.email == "b2b_d@example.com")
        )
    ).scalar_one()

    scan = Scan(
        id=uuid.uuid4(),
        patient_id=patient.id,
        uploaded_by_id=patient.id,
        title="PA Chest X-Ray",
        scan_category="chest-xray",
        original_filename="pa.png",
        storage_key=f"patients/{patient.id}/scans/{uuid.uuid4().hex}.png",
        file_format="png",
        mime_type="image/png",
        file_size_bytes=1024,
        processing_status="processed",
    )
    analysis = AIAnalysis(
        id=uuid.uuid4(),
        scan_id=scan.id,
        patient_id=patient.id,
        status="completed",
        predicted_class="Cardiomegaly",
        confidence=0.72,
        confidence_values={"Cardiomegaly": 0.72, "Effusion": 0.14},
        findings="AI score summary.",
    )
    legacy = MedicalReport(
        id=uuid.uuid4(),
        patient_id=patient.id,
        title="Prior Legacy Report",
        source_type="doctor_verified",
        status="verified",
        summary="Legacy summary",
        key_findings=[],
        created_at=datetime.now(timezone.utc),
    )
    generated = GeneratedReport(
        id=uuid.uuid4(),
        patient_id=patient.id,
        report_type="patient_summary",
        title="Generated Summary PDF",
        storage_key=f"patients/{patient.id}/reports/{uuid.uuid4().hex}.pdf",
        file_size_bytes=2048,
        generation_status="completed",
    )
    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        scan_id=str(scan.id),
        scan_title="PA Chest X-Ray",
        scan_category="chest-xray",
        submitted_at=datetime.now(timezone.utc),
        status="pending_review",
        priority="normal",
        patient_note="Follow-up check",
    )
    db_session.add_all([scan, analysis, legacy, generated, case])
    await db_session.commit()

    resp = await client.get(f"/doctor/cases/{case.id}")
    assert resp.status_code == 200, resp.text
    body = resp.json()

    finding_labels = {f["label"] for f in body["aiFindings"]}
    assert "Cardiomegaly" in finding_labels
    assert "Effusion" in finding_labels
    assert len(body["previousScans"]) == 1
    assert body["previousScans"][0]["id"] == str(scan.id)
    report_ids = {r["id"] for r in body["previousReports"]}
    assert str(legacy.id) in report_ids
    assert str(generated.id) in report_ids


@pytest.mark.asyncio
async def test_case_save_draft_preserves_status_and_blocks_verified(
    client: AsyncClient, db_session: AsyncSession
):
    """Save Draft preserves pending_review status and rejects modifications after verification."""
    await _register_patient(client, "draft_p@example.com")
    await _register_doctor(client, "draft_d@example.com")
    await _login_doctor(client, "draft_d@example.com")

    patient = (
        await db_session.execute(
            select(User).where(User.email == "draft_p@example.com")
        )
    ).scalar_one()
    doctor = (
        await db_session.execute(
            select(User).where(User.email == "draft_d@example.com")
        )
    ).scalar_one()

    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        scan_title="Draft Case X-Ray",
        scan_category="chest-xray",
        submitted_at=datetime.now(timezone.utc),
        status="pending_review",
        priority="normal",
    )
    db_session.add(case)
    await db_session.commit()

    # Save Draft with status == current status ("pending_review") -> allowed
    draft = await client.patch(
        f"/doctor/cases/{case.id}",
        json={
            "status": "pending_review",
            "findings": "Initial draft finding",
            "observations": "Draft observation",
            "doctorNotes": "Working notes",
        },
    )
    assert draft.status_code == 200, draft.text

    detail = await client.get(f"/doctor/cases/{case.id}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "pending_review"
    assert detail.json()["doctorFindings"] == "Initial draft finding"
    assert detail.json()["doctorObservations"] == "Draft observation"
    assert detail.json()["doctorNotes"] == "Working notes"

    # Now verify the case
    verify = await client.patch(
        f"/doctor/cases/{case.id}",
        json={"status": "verified", "findings": "Final signed finding"},
    )
    assert verify.status_code == 200, verify.text

    # Draft edits on a verified case must be rejected
    bad_draft = await client.patch(
        f"/doctor/cases/{case.id}",
        json={"status": "verified", "findings": "Illegal post-sign edit"},
    )
    assert bad_draft.status_code == 400


@pytest.mark.asyncio
async def test_doctor_conversation_create_and_history_isolation(
    client: AsyncClient,
):
    """Doctor can create a conversation, retrieve it in history, and other doctors cannot read it."""
    await _register_doctor(client, "conv_d1@example.com")
    await _login_doctor(client, "conv_d1@example.com")

    created = await client.post(
        "/doctor/assistant/conversations",
        json={"title": "Case Note Structuring"},
    )
    assert created.status_code == 201, created.text
    conv_id = created.json()["id"]

    listed = await client.get("/doctor/assistant/conversations")
    assert listed.status_code == 200
    assert any(c["id"] == conv_id for c in listed.json())

    detail = await client.get(f"/doctor/assistant/conversations/{conv_id}")
    assert detail.status_code == 200
    assert detail.json()["title"] == "Case Note Structuring"

    # Different doctor cannot read d1's conversation
    await client.post("/doctor/auth/logout")
    await _register_doctor(client, "conv_d2@example.com")
    await _login_doctor(client, "conv_d2@example.com")
    assert (
        await client.get(f"/doctor/assistant/conversations/{conv_id}")
    ).status_code == 404
