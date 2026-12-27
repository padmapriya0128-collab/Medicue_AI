import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def _register_and_login_doctor(client: AsyncClient, email: str) -> str:
    reg = await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr Multi Day",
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
    return email


@pytest.mark.asyncio
async def test_bulk_schedule_create_conflict_add_replace_and_patient_visibility(
    client: AsyncClient, db_session: AsyncSession
):
    await _register_and_login_doctor(client, "bulk_d1@example.com")
    doctor = (
        await db_session.execute(
            select(User).where(User.email == "bulk_d1@example.com")
        )
    ).scalar_one()

    # 1. Bulk create Mon (0), Tue (1), Thu (3), Fri (4): 09:00-13:00 with 11:00-11:30 break
    res = await client.post(
        "/doctor/schedule/bulk",
        json={
            "daysOfWeek": [0, 1, 3, 4],
            "startTime": "09:00",
            "endTime": "13:00",
            "slotDurationMinutes": 30,
            "breakStartTime": "11:00",
            "breakEndTime": "11:30",
            "allowInPerson": True,
            "allowTeleconsultation": True,
            "conflictMode": "error",
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["hasConflicts"] is False
    assert body["createdCount"] == 4
    assert body["replacedCount"] == 0
    assert body["conflictCount"] == 0

    # 2. Default conflictMode="error" refuses to silently overwrite existing days
    conflict_res = await client.post(
        "/doctor/schedule/bulk",
        json={
            "daysOfWeek": [0, 2],  # Mon exists, Wed does not
            "startTime": "10:00",
            "endTime": "14:00",
            "slotDurationMinutes": 30,
            "allowInPerson": True,
            "allowTeleconsultation": True,
            "conflictMode": "error",
        },
    )
    assert conflict_res.status_code == 200, conflict_res.text
    c_body = conflict_res.json()
    assert c_body["hasConflicts"] is True
    assert c_body["createdCount"] == 0
    assert c_body["conflictCount"] == 1
    assert any(r["dayOfWeek"] == 0 and r["status"] == "conflict" for r in c_body["results"])

    # Confirm Mon still has original 09:00-13:00 and Wed was not created
    sched_after_conflict = (await client.get("/doctor/schedule")).json()
    assert len(sched_after_conflict) == 4
    assert all(s["dayOfWeek"] != 2 for s in sched_after_conflict)

    # 3. conflictMode="add" adds non-overlapping afternoon period to Mon & creates Wed,
    #    while reporting overlap if a period overlaps existing hours
    add_res = await client.post(
        "/doctor/schedule/bulk",
        json={
            "daysOfWeek": [0, 2],
            "startTime": "15:00",
            "endTime": "17:00",
            "slotDurationMinutes": 30,
            "allowInPerson": False,
            "allowTeleconsultation": True,
            "conflictMode": "add",
        },
    )
    assert add_res.status_code == 200, add_res.text
    assert add_res.json()["createdCount"] == 2
    assert add_res.json()["conflictCount"] == 0

    # Overlapping add on Mon is skipped cleanly
    overlap_res = await client.post(
        "/doctor/schedule/bulk",
        json={
            "daysOfWeek": [0],
            "startTime": "12:00",
            "endTime": "14:00",
            "slotDurationMinutes": 30,
            "allowInPerson": True,
            "allowTeleconsultation": True,
            "conflictMode": "add",
        },
    )
    assert overlap_res.status_code == 200
    assert overlap_res.json()["conflictCount"] == 1
    assert overlap_res.json()["createdCount"] == 0

    # 4. conflictMode="replace" replaces ONLY selected day (Thu=3) without touching Fri=4
    replace_res = await client.post(
        "/doctor/schedule/bulk",
        json={
            "daysOfWeek": [3],
            "startTime": "10:00",
            "endTime": "12:00",
            "slotDurationMinutes": 30,
            "allowInPerson": True,
            "allowTeleconsultation": False,
            "conflictMode": "replace",
        },
    )
    assert replace_res.status_code == 200
    assert replace_res.json()["replacedCount"] == 1

    all_scheds = (await client.get("/doctor/schedule")).json()
    thu = [s for s in all_scheds if s["dayOfWeek"] == 3]
    fri = [s for s in all_scheds if s["dayOfWeek"] == 4]
    assert len(thu) == 1 and thu[0]["startTime"] == "10:00" and thu[0]["endTime"] == "12:00"
    assert len(fri) == 1 and fri[0]["startTime"] == "09:00" and fri[0]["endTime"] == "13:00"

    # 5. Patient availability reads both morning (excl. 11:00-11:30 break) and afternoon periods on Monday
    await client.post("/doctor/auth/logout")
    await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Bulk Patient",
            "email": "bulk_p@example.com",
            "phone": "9876543210",
            "password": "StrongPassword!1",
            "confirmPassword": "StrongPassword!1",
        },
    )
    await client.post(
        "/patient/auth/login",
        json={"email": "bulk_p@example.com", "password": "StrongPassword!1"},
    )
    # 2027-01-18 is a Monday
    avail = await client.get(
        f"/patient/doctors/{doctor.id}/availability",
        params={"date": "2027-01-18", "consultationType": "teleconsultation"},
    )
    assert avail.status_code == 200, avail.text
    slots = avail.json()["slots"]
    assert "09:00" in slots
    assert "11:00" not in slots  # break excluded
    assert "15:00" in slots      # added afternoon period included
    assert avail.json()["hasSchedule"] is True
