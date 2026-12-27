import uuid
from datetime import datetime, time, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Appointment, DoctorSchedule, Scan, User


async def _register_and_login_patient(client: AsyncClient, email: str) -> User:
    reg = await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Approval Patient",
            "email": email,
            "phone": "9876543210",
            "password": "StrongPassword!1",
            "confirmPassword": "StrongPassword!1",
        },
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/patient/auth/login",
        json={"email": email, "password": "StrongPassword!1"},
    )
    assert login.status_code == 200, login.text


async def _register_and_login_doctor(client: AsyncClient, email: str):
    reg = await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr Approval",
            "email": email,
            "phone": "9123456780",
            "specialty": "Pulmonology",
            "registrationNumber": f"LIC-{uuid.uuid4().hex[:8]}",
            "password": "StrongPassword!1",
            "confirmPassword": "StrongPassword!1",
        },
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/doctor/auth/login",
        json={"email": email, "password": "StrongPassword!1"},
    )
    assert login.status_code == 200, login.text


@pytest.mark.asyncio
async def test_doctor_approval_auth_idempotency_and_preservation(
    client: AsyncClient, db_session: AsyncSession
):
    await _register_and_login_doctor(client, "app_d1@example.com")
    d1 = (
        await db_session.execute(
            select(User).where(User.email == "app_d1@example.com")
        )
    ).scalar_one()

    for dow in range(7):
        db_session.add(
            DoctorSchedule(
                id=uuid.uuid4(),
                doctor_id=d1.id,
                day_of_week=dow,
                start_time=time(9, 0),
                end_time=time(13, 0),
                slot_duration_minutes=30,
                is_active=True,
                allow_in_person=True,
                allow_teleconsultation=True,
            )
        )
    await db_session.commit()
    await client.post("/doctor/auth/logout")

    await _register_and_login_patient(client, "app_p1@example.com")
    p1 = (
        await db_session.execute(
            select(User).where(User.email == "app_p1@example.com")
        )
    ).scalar_one()

    scan = Scan(
        id=uuid.uuid4(),
        patient_id=p1.id,
        uploaded_by_id=p1.id,
        title="Attached Chest X-Ray",
        scan_category="chest-xray",
        original_filename="attached.png",
        storage_key=f"patients/{p1.id}/scans/{uuid.uuid4().hex}.png",
        file_format="png",
        mime_type="image/png",
        file_size_bytes=512,
        processing_status="processed",
    )
    db_session.add(scan)
    await db_session.commit()

    # Patient books appointment
    book = await client.post(
        "/patient/appointments",
        json={
            "doctorId": str(d1.id),
            "appointmentDate": "2027-01-20",
            "timeSlot": "10:00",
            "consultationType": "in_person",
            "reasonForVisit": "Chest discomfort",
            "attachedScanId": str(scan.id),
        },
    )
    assert book.status_code == 201, book.text

    appt = (
        await db_session.execute(
            select(Appointment).where(Appointment.patient_id == p1.id)
        )
    ).scalar_one()
    assert appt.status == "pending"

    # Patient CANNOT approve their own appointment -> 403 Insufficient permissions
    pat_approve = await client.patch(
        f"/doctor/appointments/{appt.id}",
        json={"action": "accept"},
    )
    assert pat_approve.status_code == 403
    assert pat_approve.json()["detail"] == "Insufficient permissions"

    # Unassigned doctor CANNOT approve d1's appointment -> 404
    await client.post("/patient/auth/logout")
    await _register_and_login_doctor(client, "app_d2@example.com")
    other_approve = await client.patch(
        f"/doctor/appointments/{appt.id}",
        json={"action": "accept"},
    )
    assert other_approve.status_code == 404

    # Assigned doctor approves -> confirmed & preserves reason + attached scan
    await client.post("/doctor/auth/logout")
    await client.post(
        "/doctor/auth/login",
        json={"email": "app_d1@example.com", "password": "StrongPassword!1"},
    )
    approve = await client.patch(
        f"/doctor/appointments/{appt.id}",
        json={"action": "accept"},
    )
    assert approve.status_code == 200, approve.text

    # Re-approving already confirmed appointment is handled idempotently
    re_approve = await client.patch(
        f"/doctor/appointments/{appt.id}",
        json={"action": "accept"},
    )
    assert re_approve.status_code == 200
    assert "already confirmed" in re_approve.json()["message"].lower()

    # Doctor appointment list reflects confirmed status + preserved data
    listed = await client.get("/doctor/appointments")
    assert listed.status_code == 200
    item = listed.json()[0]
    assert item["status"] == "confirmed"
    assert item["reasonForVisit"] == "Chest discomfort"
    assert item["attachedScanId"] == str(scan.id)

    # Invalid action rejected by schema validation with 422
    invalid = await client.patch(
        f"/doctor/appointments/{appt.id}",
        json={"action": "teleport"},
    )
    assert invalid.status_code == 422
