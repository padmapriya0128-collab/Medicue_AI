"""End-to-end tests for Doctor Availability Management & Patient Appointment Booking."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.core.security import hash_password
from app.models.user import DoctorProfile, User
from app.services.scheduling import compute_doctor_available_slots, generate_slots_for_window

IST = ZoneInfo("Asia/Kolkata")


def _next_weekday(target_weekday: int, min_days_ahead: int = 2) -> date:
    d = datetime.now(IST).date() + timedelta(days=min_days_ahead)
    while d.weekday() != target_weekday:
        d += timedelta(days=1)
    return d


def _make_user(db_session, email: str, role: str, full_name: str, password: str = "SecurePass123") -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password(password),
        role=role,
        full_name=full_name,
        is_active=True,
    )
    db_session.add(u)
    return u


def _make_doctor_profile(db_session, doctor: User, specialty: str = "Pulmonology") -> DoctorProfile:
    p = DoctorProfile(
        user_id=doctor.id,
        specialty=specialty,
        registration_number=f"REG{uuid.uuid4().hex[:8].upper()}",
        qualifications="MD",
        experience_years="5",
        clinic_or_hospital="MediCue Test Clinic",
        location="Coimbatore",
    )
    db_session.add(p)
    return p


async def _login(client, role: str, email: str, password: str = "SecurePass123"):
    resp = await client.post(f"/{role}/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text


@pytest.mark.asyncio
async def test_doctor_save_update_and_isolate_weekly_schedule(client, db_session):
    doc_a = _make_user(db_session, "doc.a@example.com", "doctor", "Dr. A")
    doc_b = _make_user(db_session, "doc.b@example.com", "doctor", "Dr. B")
    _make_doctor_profile(db_session, doc_a)
    _make_doctor_profile(db_session, doc_b)
    await db_session.commit()

    # Doctor A saves weekly schedule with break
    await _login(client, "doctor", "doc.a@example.com")
    create_resp = await client.post(
        "/doctor/schedule",
        json={
            "dayOfWeek": 0,
            "startTime": "09:00",
            "endTime": "13:00",
            "slotDurationMinutes": 30,
            "breakStartTime": "11:00",
            "breakEndTime": "11:30",
            "allowInPerson": True,
            "allowTeleconsultation": False,
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    sched = create_resp.json()
    assert sched["breakStartTime"] == "11:00"
    assert sched["breakEndTime"] == "11:30"
    assert sched["allowInPerson"] is True
    assert sched["allowTeleconsultation"] is False

    # Doctor A overlaps rejected (409)
    overlap_resp = await client.post(
        "/doctor/schedule",
        json={
            "dayOfWeek": 0,
            "startTime": "12:00",
            "endTime": "15:00",
            "slotDurationMinutes": 30,
        },
    )
    assert overlap_resp.status_code == 409

    # Doctor A updates schedule
    patch_resp = await client.patch(
        f"/doctor/schedule/{sched['id']}",
        json={"allowTeleconsultation": True, "endTime": "12:30"},
    )
    assert patch_resp.status_code == 200, patch_resp.text
    assert patch_resp.json()["allowTeleconsultation"] is True
    assert patch_resp.json()["endTime"] == "12:30"

    # Doctor B cannot see, update, or delete Doctor A's schedule
    await _login(client, "doctor", "doc.b@example.com")
    list_b = await client.get("/doctor/schedule")
    assert list_b.status_code == 200
    assert list_b.json() == []
    assert (await client.patch(f"/doctor/schedule/{sched['id']}", json={"isActive": False})).status_code == 404
    assert (await client.delete(f"/doctor/schedule/{sched['id']}")).status_code == 404


def test_generate_slots_excludes_break_and_respects_duration():
    slots = generate_slots_for_window(
        time(9, 0),
        time(13, 0),
        30,
        break_start=time(11, 0),
        break_end=time(11, 30),
    )
    assert slots == ["09:00", "09:30", "10:00", "10:30", "11:30", "12:00", "12:30"]


def test_serialize_utc_iso_preserves_offsets_and_marks_naive_utc():
    from app.services.scheduling import IST, serialize_utc_iso

    # Naive SQLite UTC datetime representing 2027-01-26 00:00:00 IST
    naive_utc = datetime(2027, 1, 25, 18, 30, 0)
    assert serialize_utc_iso(naive_utc) == "2027-01-25T18:30:00Z"

    # Already UTC-aware datetime keeps explicit offset without double conversion
    aware_utc = datetime(2027, 1, 25, 18, 30, 0, tzinfo=timezone.utc)
    assert serialize_utc_iso(aware_utc) == "2027-01-25T18:30:00+00:00"

    # Already IST-aware datetime keeps +05:30 offset untouched
    aware_ist = datetime(2027, 1, 26, 0, 0, 0, tzinfo=IST)
    assert serialize_utc_iso(aware_ist) == "2027-01-26T00:00:00+05:30"


@pytest.mark.asyncio
async def test_past_times_excluded_in_asia_kolkata(db_session):
    from app.models.user import DoctorSchedule

    doc = _make_user(db_session, "doc.ist@example.com", "doctor", "Dr. IST")
    _make_doctor_profile(db_session, doc)
    today_ist = datetime(2027, 3, 10, 10, 15, tzinfo=IST)
    db_session.add(
        DoctorSchedule(
            id=uuid.uuid4(),
            doctor_id=doc.id,
            day_of_week=today_ist.weekday(),
            start_time=time(9, 0),
            end_time=time(12, 0),
            slot_duration_minutes=30,
            allow_in_person=True,
            allow_teleconsultation=True,
            is_active=True,
        )
    )
    await db_session.commit()

    slots, has_schedule, _ = await compute_doctor_available_slots(
        db_session,
        doc.id,
        today_ist.date(),
        current_time_ist=today_ist,
    )
    assert has_schedule is True
    assert slots == ["10:30", "11:00", "11:30"]


@pytest.mark.asyncio
async def test_full_doctor_patient_doctor_booking_and_exceptions(client, db_session):
    doc = _make_user(db_session, "doc.flow@example.com", "doctor", "Dr. Flow")
    pat1 = _make_user(db_session, "pat1@example.com", "patient", "Patient One")
    pat2 = _make_user(db_session, "pat2@example.com", "patient", "Patient Two")
    _make_doctor_profile(db_session, doc)
    await db_session.commit()

    target_monday = _next_weekday(0, min_days_ahead=3)
    leave_monday = target_monday + timedelta(days=7)

    # Doctor configures Monday 09:00-12:00 (30m), break 10:00-10:30, in-person only
    await _login(client, "doctor", "doc.flow@example.com")
    sched_resp = await client.post(
        "/doctor/schedule",
        json={
            "dayOfWeek": 0,
            "startTime": "09:00",
            "endTime": "12:00",
            "slotDurationMinutes": 30,
            "breakStartTime": "10:00",
            "breakEndTime": "10:30",
            "allowInPerson": True,
            "allowTeleconsultation": False,
        },
    )
    assert sched_resp.status_code == 201, sched_resp.text

    # Doctor marks next Monday as leave
    exc_resp = await client.post(
        "/doctor/schedule/exceptions",
        json={
            "exceptionDate": leave_monday.isoformat(),
            "exceptionType": "leave",
            "reason": "Medical conference",
        },
    )
    assert exc_resp.status_code == 201, exc_resp.text

    # Patient checks availability for in-person vs teleconsultation vs leave date
    await _login(client, "patient", "pat1@example.com")
    avail_in = await client.get(
        f"/patient/doctors/{doc.id}/availability?date={target_monday.isoformat()}&consultationType=in_person"
    )
    assert avail_in.status_code == 200
    assert avail_in.json()["slots"] == ["09:00", "09:30", "10:30", "11:00", "11:30"]
    assert avail_in.json()["timezone"] == "Asia/Kolkata"

    avail_tele = await client.get(
        f"/patient/doctors/{doc.id}/availability?date={target_monday.isoformat()}&consultationType=teleconsultation"
    )
    assert avail_tele.status_code == 200
    assert avail_tele.json()["slots"] == []

    avail_leave = await client.get(
        f"/patient/doctors/{doc.id}/availability?date={leave_monday.isoformat()}&consultationType=in_person"
    )
    assert avail_leave.status_code == 200
    assert avail_leave.json()["slots"] == []
    assert "unavailable" in (avail_leave.json()["message"] or "").lower()

    # Patient cannot book during break or wrong consultation type
    break_book = await client.post(
        "/patient/appointments",
        json={
            "doctorId": str(doc.id),
            "appointmentDate": target_monday.isoformat(),
            "timeSlot": "10:00",
            "consultationType": "in_person",
        },
    )
    assert break_book.status_code == 400

    tele_book = await client.post(
        "/patient/appointments",
        json={
            "doctorId": str(doc.id),
            "appointmentDate": target_monday.isoformat(),
            "timeSlot": "09:00",
            "consultationType": "teleconsultation",
        },
    )
    assert tele_book.status_code == 400

    # Patient 1 books 09:30 in-person successfully
    ok_book = await client.post(
        "/patient/appointments",
        json={
            "doctorId": str(doc.id),
            "appointmentDate": target_monday.isoformat(),
            "timeSlot": "09:30",
            "consultationType": "in_person",
            "reasonForVisit": "Follow-up consultation",
        },
    )
    assert ok_book.status_code == 201, ok_book.text

    # 09:30 is immediately excluded from availability
    avail_after = await client.get(
        f"/patient/doctors/{doc.id}/availability?date={target_monday.isoformat()}&consultationType=in_person"
    )
    assert "09:30" not in avail_after.json()["slots"]

    # Patient 2 double-booking 09:30 is rejected with 409
    await _login(client, "patient", "pat2@example.com")
    dup_book = await client.post(
        "/patient/appointments",
        json={
            "doctorId": str(doc.id),
            "appointmentDate": target_monday.isoformat(),
            "timeSlot": "09:30",
            "consultationType": "in_person",
        },
    )
    assert dup_book.status_code == 409

    # Doctor sees the new appointment and accepts it
    await _login(client, "doctor", "doc.flow@example.com")
    doc_appts = await client.get("/doctor/appointments")
    assert doc_appts.status_code == 200
    assert len(doc_appts.json()) == 1
    appt_id = doc_appts.json()[0]["id"]
    assert doc_appts.json()[0]["timeSlot"] == "09:30"

    accept_resp = await client.patch(
        f"/doctor/appointments/{appt_id}",
        json={"action": "accept"},
    )
    assert accept_resp.status_code == 200
    assert (await client.get("/doctor/appointments")).json()[0]["status"] == "confirmed"
