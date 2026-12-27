import uuid
from datetime import datetime, time, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.community import _format_date_label, _format_schedule_label
from app.models.user import (
    AIAnalysis,
    DoctorReviewRequest,
    DoctorSchedule,
    MedicalReport,
    Scan,
    User,
)
from app.services.scheduling import IST


async def _register_patient(client: AsyncClient, email: str):
    resp = await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Batch 2A Patient",
            "email": email,
            "phone": "9876543210",
            "password": "StrongPassword!1",
            "confirmPassword": "StrongPassword!1",
        },
    )
    assert resp.status_code == 201, resp.text


async def _login_patient(client: AsyncClient, email: str):
    resp = await client.post(
        "/patient/auth/login",
        json={"email": email, "password": "StrongPassword!1"},
    )
    assert resp.status_code == 200, resp.text


async def _register_doctor(client: AsyncClient, email: str):
    resp = await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr Batch 2A",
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


def test_community_timezone_formatting_ist():
    """BUG 6: UTC timestamps convert cleanly to Asia/Kolkata without double conversion."""
    start_utc = datetime(2026, 12, 26, 3, 30, tzinfo=timezone.utc)
    end_utc = datetime(2026, 12, 26, 11, 30, tzinfo=timezone.utc)
    assert _format_date_label(start_utc) == "Dec 26, 2026"
    assert _format_schedule_label(start_utc, end_utc) == "09:00 AM – 05:00 PM IST"

    # Naive datetime is treated as UTC
    start_naive = datetime(2026, 12, 26, 3, 30)
    end_naive = datetime(2026, 12, 26, 11, 30)
    assert _format_schedule_label(start_naive, end_naive) == "09:00 AM – 05:00 PM IST"

    # Already-IST tz-aware datetime is NOT double-converted (+05:30 applied once)
    start_ist = datetime(2026, 12, 26, 9, 0, tzinfo=IST)
    end_ist = datetime(2026, 12, 26, 17, 0, tzinfo=IST)
    assert _format_schedule_label(start_ist, end_ist) == "09:00 AM – 05:00 PM IST"

    # Day rollover UTC -> IST (20:00 UTC -> 01:30 AM next day IST)
    late_utc = datetime(2027, 2, 2, 20, 0, tzinfo=timezone.utc)
    assert _format_date_label(late_utc) == "Feb 03, 2027"

    # Date-only midnight-to-midnight IST event
    all_day_start = datetime(2027, 2, 3, 0, 0, tzinfo=IST)
    all_day_end = datetime(2027, 2, 5, 0, 0, tzinfo=IST)
    assert _format_schedule_label(all_day_start, all_day_end) == "All day (IST)"


@pytest.mark.asyncio
async def test_review_request_empty_vs_missing_scan(
    client: AsyncClient, db_session: AsyncSession
):
    """BUG 5: Valid unreviewed scan returns 200 null; missing/other-patient scan returns 404."""
    await _register_patient(client, "rr_p1@example.com")
    await _login_patient(client, "rr_p1@example.com")

    user = (
        await db_session.execute(
            select(User).where(User.email == "rr_p1@example.com")
        )
    ).scalar_one()

    scan = Scan(
        id=uuid.uuid4(),
        patient_id=user.id,
        uploaded_by_id=user.id,
        title="Unreviewed Chest X-Ray",
        scan_category="chest-xray",
        original_filename="unreviewed.png",
        storage_key=f"patients/{user.id}/scans/{uuid.uuid4().hex}.png",
        file_format="png",
        mime_type="image/png",
        file_size_bytes=512,
        processing_status="processed",
    )
    db_session.add(scan)
    await db_session.commit()

    # Nonexistent scan -> 404
    missing_resp = await client.get(
        f"/patient/scans/{uuid.uuid4()}/review-request"
    )
    assert missing_resp.status_code == 404

    # Valid scan with no review request -> 200 null
    empty_resp = await client.get(f"/patient/scans/{scan.id}/review-request")
    assert empty_resp.status_code == 200
    assert empty_resp.json() is None

    # Create a real review request -> 200 with payload
    rr = DoctorReviewRequest(
        id=uuid.uuid4(),
        scan_id=scan.id,
        patient_id=user.id,
        status="pending",
        patient_note="Please check this scan",
    )
    db_session.add(rr)
    await db_session.commit()

    present_resp = await client.get(f"/patient/scans/{scan.id}/review-request")
    assert present_resp.status_code == 200
    assert present_resp.json()["id"] == str(rr.id)
    assert present_resp.json()["status"] == "pending"

    # Another patient cannot view this scan's review request -> 404
    await client.post("/patient/auth/logout")
    await _register_patient(client, "rr_p2@example.com")
    await _login_patient(client, "rr_p2@example.com")
    other_resp = await client.get(f"/patient/scans/{scan.id}/review-request")
    assert other_resp.status_code == 404


@pytest.mark.asyncio
async def test_dashboard_counts_both_report_types(
    client: AsyncClient, db_session: AsyncSession
):
    """BUG 7: Dashboard includes legacy MedicalReport and GeneratedReport without duplicates."""
    await _register_patient(client, "dash_p1@example.com")
    await _login_patient(client, "dash_p1@example.com")

    user = (
        await db_session.execute(
            select(User).where(User.email == "dash_p1@example.com")
        )
    ).scalar_one()

    # Empty state: 0 reports
    d0 = await client.get("/patient/dashboard")
    assert d0.status_code == 200
    assert len(d0.json()["reports"]) == 0

    # Add 1 legacy MedicalReport
    legacy = MedicalReport(
        id=uuid.uuid4(),
        patient_id=user.id,
        title="Legacy Report",
        source_type="doctor_verified",
        status="verified",
        summary="Verified summary",
        key_findings=[],
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(legacy)
    await db_session.commit()

    d1 = await client.get("/patient/dashboard")
    assert len(d1.json()["reports"]) == 1

    # Add 1 GeneratedReport via real endpoint
    gen = await client.post(
        "/patient/reports/generate",
        json={"reportType": "patient_summary", "title": "Generated Summary"},
    )
    assert gen.status_code == 201, gen.text
    gen_id = gen.json()["id"]

    # Mixed records: both appear once (total 2)
    d2 = await client.get("/patient/dashboard")
    report_ids = [r["id"] for r in d2.json()["reports"]]
    assert len(report_ids) == 2
    assert str(legacy.id) in report_ids
    assert gen_id in report_ids


@pytest.mark.asyncio
async def test_appointment_attached_scan_and_doctor_visibility(
    client: AsyncClient, db_session: AsyncSession
):
    """BUG 8: Patient can attach own scan to appointment; other patient's scan rejected; doctor sees details."""
    await _register_doctor(client, "appt_doc@example.com")
    doctor = (
        await db_session.execute(
            select(User).where(User.email == "appt_doc@example.com")
        )
    ).scalar_one()

    # Configure a real schedule for this isolated test doctor only (every day 09:00-17:00)
    for dow in range(7):
        db_session.add(
            DoctorSchedule(
                id=uuid.uuid4(),
                doctor_id=doctor.id,
                day_of_week=dow,
                start_time=time(9, 0),
                end_time=time(17, 0),
                slot_duration_minutes=30,
                is_active=True,
                allow_in_person=True,
                allow_teleconsultation=True,
            )
        )
    await db_session.commit()

    # Patient 1 + scan with completed analysis
    await _register_patient(client, "appt_p1@example.com")
    await _login_patient(client, "appt_p1@example.com")
    p1 = (
        await db_session.execute(
            select(User).where(User.email == "appt_p1@example.com")
        )
    ).scalar_one()
    scan = Scan(
        id=uuid.uuid4(),
        patient_id=p1.id,
        uploaded_by_id=p1.id,
        title="Baseline Chest X-Ray",
        scan_category="chest-xray",
        original_filename="baseline.png",
        storage_key=f"patients/{p1.id}/scans/{uuid.uuid4().hex}.png",
        file_format="png",
        mime_type="image/png",
        file_size_bytes=1024,
        processing_status="processed",
    )
    analysis = AIAnalysis(
        id=uuid.uuid4(),
        scan_id=scan.id,
        patient_id=p1.id,
        status="completed",
        predicted_class="Effusion",
        confidence=0.61,
        confidence_values={"Effusion": 0.61},
        findings="AI prediction score only.",
    )
    db_session.add_all([scan, analysis])
    await db_session.commit()

    # Fetch an available slot dynamically
    target_date = "2027-01-15"
    avail = await client.get(
        f"/patient/doctors/{doctor.id}/availability",
        params={"date": target_date, "consultationType": "in_person"},
    )
    assert avail.status_code == 200
    slot = avail.json()["slots"][0]

    # Book with attached scan
    book = await client.post(
        "/patient/appointments",
        json={
            "doctorId": str(doctor.id),
            "appointmentDate": target_date,
            "timeSlot": slot,
            "consultationType": "in_person",
            "reasonForVisit": "Persistent cough",
            "attachedScanId": str(scan.id),
        },
    )
    assert book.status_code == 201, book.text

    # Confirm patient appointments list exposes attached scan metadata
    p_appts = await client.get("/patient/appointments")
    assert p_appts.status_code == 200
    assert p_appts.json()[0]["attachedScanId"] == str(scan.id)
    assert p_appts.json()[0]["reasonForVisit"] == "Persistent cough"

    # Patient 2 cannot attach Patient 1's scan
    await client.post("/patient/auth/logout")
    await _register_patient(client, "appt_p2@example.com")
    await _login_patient(client, "appt_p2@example.com")
    slot2 = avail.json()["slots"][1]
    bad_book = await client.post(
        "/patient/appointments",
        json={
            "doctorId": str(doctor.id),
            "appointmentDate": target_date,
            "timeSlot": slot2,
            "consultationType": "in_person",
            "attachedScanId": str(scan.id),
        },
    )
    assert bad_book.status_code == 404

    # Doctor sees Patient 1's attached scan details and existing AI status/top finding
    await client.post("/patient/auth/logout")
    await _login_doctor(client, "appt_doc@example.com")
    d_appts = await client.get("/doctor/appointments")
    assert d_appts.status_code == 200
    item = d_appts.json()[0]
    assert item["attachedScanId"] == str(scan.id)
    assert item["attachedScanTitle"] == "Baseline Chest X-Ray"
    assert item["attachedScanImageUrl"] == f"/doctor/scans/{scan.id}/view"
    assert item["attachedScanAiStatus"] == "completed"
    assert item["attachedScanTopFinding"] == "Effusion"
    assert item["reasonForVisit"] == "Persistent cough"
