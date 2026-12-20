import asyncio
import uuid
from datetime import datetime, timezone, timedelta

import pytest
from httpx import AsyncClient

from app.core.security import hash_password
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models.user import (
    User,
    DoctorProfile,
    CommunityProgram,
    CommunityRegistration,
)
from sqlalchemy import select



PATIENT_REGISTER = {
    "fullName": "Patient One",
    "email": "patient.one@example.com",
    "phone": "+1234567890",
    "password": "Password123",
    "confirmPassword": "Password123",
}

DOCTOR_REGISTER = {
    "fullName": "Dr. Jane Smith",
    "email": "dr.jane@example.com",
    "specialty": "Cardiology",
    "registrationNumber": "REG000001",
    "password": "SecurePass123",
}


async def _register_and_login(client: AsyncClient, role: str, email: str, password: str):
    if role == "patient":
        await client.post(
            "/patient/auth/register",
            json={**PATIENT_REGISTER, "email": email, "password": password, "confirmPassword": password},
        )
        login = await client.post(
            "/patient/auth/login", json={"email": email, "password": password}
        )
    else:
        await client.post(
            "/doctor/auth/register",
            json={**DOCTOR_REGISTER, "email": email, "password": password},
        )
        login = await client.post(
            "/doctor/auth/login", json={"email": email, "password": password}
        )
    assert login.status_code == 200, login.text
    assert "medicue_session" in client.cookies


def _make_user(
    db_session,
    email: str,
    role: str,
    full_name: str,
    password: str = "Password123",
) -> User:
    user = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password(password),
        role=role,
        full_name=full_name,
        is_active=True,
    )
    db_session.add(user)
    return user


def _make_doctor_profile(
    db_session,
    user: User,
    specialty: str = "Cardiology",
    location: str = "City Hospital",
    clinic: str = "Heart Clinic",
    experience_years: str = "8",
    languages: str = "English, Spanish",
    bio: str = "Experienced cardiologist.",
    registration_number: str | None = None,
) -> DoctorProfile:
    profile = DoctorProfile(
        user_id=user.id,
        specialty=specialty,
        registration_number=registration_number or f"REG{uuid.uuid4().hex[:8].upper()}",
        qualifications="MD, Board Certified",
        experience_years=experience_years,
        clinic_or_hospital=clinic,
        location=location,
        languages=languages,
        consultation_fee_label="$150",
        bio=bio,
        next_available_label="Tomorrow 10 AM",
        booking_url="https://example.com/book",
    )
    db_session.add(profile)
    return profile


def _make_program(
    db_session,
    program_type: str = "medical_camp",
    status: str = "active",
    title: str | None = None,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
    seats_total: int | None = 20,
    seats_available: int | None = 20,
    created_by: User | None = None,
) -> CommunityProgram:
    now = datetime.now(timezone.utc)
    if starts_at is None:
        starts_at = now + timedelta(days=7)
    if ends_at is None:
        ends_at = now + timedelta(days=8)
    program = CommunityProgram(
        id=uuid.uuid4(),
        title=title or f"{program_type.replace('_', ' ').title()} Program",
        program_type=program_type,
        organizer="Community Health Org",
        description="A community health program.",
        location="Community Center",
        starts_at=starts_at,
        ends_at=ends_at,
        seats_total=seats_total,
        seats_available=seats_available,
        status=status,
        topics=["screening", "education"],
        created_by_id=created_by.id if created_by else None,
    )
    db_session.add(program)
    return program


# ---------------- Doctor discovery ----------------


@pytest.mark.asyncio
async def test_list_patient_doctors_returns_public_info(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    doctor = _make_user(db_session, "d@example.com", "doctor", "Dr. Jane Smith")
    _make_doctor_profile(db_session, doctor, specialty="Cardiology", location="City")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.get("/patient/doctors")
    assert response.status_code == 200, response.text
    data = response.json()
    assert len(data) == 1
    doc = data[0]
    assert doc["fullName"] == "Dr. Jane Smith"
    assert doc["specialty"] == "Cardiology"
    assert doc["location"] == "City"
    # Private contact details must not be exposed.
    assert "email" not in doc
    assert "phone" not in doc


@pytest.mark.asyncio
async def test_list_patient_doctors_excludes_patients_and_inactive(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    active_doctor = _make_user(db_session, "d1@example.com", "doctor", "Dr. Active")
    inactive_doctor = _make_user(db_session, "d2@example.com", "doctor", "Dr. Inactive")
    inactive_doctor.is_active = False
    _make_doctor_profile(db_session, active_doctor, specialty="Radiology", location="City A")
    _make_doctor_profile(db_session, inactive_doctor, specialty="Radiology", location="City A")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.get("/patient/doctors")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["fullName"] == "Dr. Active"


@pytest.mark.asyncio
async def test_list_patient_doctors_filters(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    d1 = _make_user(db_session, "d1@example.com", "doctor", "Dr. Heart")
    d2 = _make_user(db_session, "d2@example.com", "doctor", "Dr. Bone")
    _make_doctor_profile(db_session, d1, specialty="Cardiology", location="City A")
    _make_doctor_profile(db_session, d2, specialty="Orthopedics", location="City B", clinic="Bone Center")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    by_specialty = await client.get("/patient/doctors?specialty=Cardiology")
    assert by_specialty.status_code == 200
    assert len(by_specialty.json()) == 1
    assert by_specialty.json()[0]["fullName"] == "Dr. Heart"

    by_location = await client.get("/patient/doctors?location=City%20B")
    assert by_location.status_code == 200
    assert len(by_location.json()) == 1
    assert by_location.json()[0]["fullName"] == "Dr. Bone"

    by_query = await client.get("/patient/doctors?q=Heart")
    assert by_query.status_code == 200
    assert len(by_query.json()) == 1
    assert by_query.json()[0]["fullName"] == "Dr. Heart"

    empty = await client.get("/patient/doctors?specialty=Dentistry")
    assert empty.status_code == 200
    assert empty.json() == []


@pytest.mark.asyncio
async def test_get_patient_doctor_profile(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    doctor = _make_user(db_session, "d@example.com", "doctor", "Dr. Jane Smith")
    _make_doctor_profile(
        db_session,
        doctor,
        specialty="Cardiology",
        location="City",
        languages="English, Spanish",
    )
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.get(f"/patient/doctors/{doctor.id}")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["id"] == str(doctor.id)
    assert data["fullName"] == "Dr. Jane Smith"
    assert data["languages"] == ["English", "Spanish"]
    assert data["availableSlots"] == []
    assert "email" not in data
    assert "phone" not in data


@pytest.mark.asyncio
async def test_get_patient_doctor_profile_not_found(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.get(f"/patient/doctors/{uuid.uuid4()}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_patient_doctors_requires_authentication(client):
    response = await client.get("/patient/doctors")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_list_patient_doctors_forbids_doctor(client, db_session):
    doctor = _make_user(db_session, "d@example.com", "doctor", "Dr. Jane", password="SecurePass123")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "doctor", "d@example.com", "SecurePass123")
    await db_session.close()

    response = await client.get("/patient/doctors")
    assert response.status_code == 403


# ---------------- Community programs ----------------


@pytest.mark.asyncio
async def test_list_community_programs_returns_active_only(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    now = datetime.now(timezone.utc)
    _make_program(db_session, program_type="medical_camp", status="active", title="Active Camp")
    _make_program(db_session, program_type="medical_camp", status="cancelled", title="Cancelled Camp")
    _make_program(
        db_session,
        program_type="medical_camp",
        status="inactive",
        title="Inactive Camp",
    )
    _make_program(
        db_session,
        program_type="medical_camp",
        status="active",
        title="Expired Camp",
        starts_at=now - timedelta(days=2),
        ends_at=now - timedelta(days=1),
    )
    _make_program(db_session, program_type="health_workshop", status="active", title="Active Workshop")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    camps = await client.get("/patient/community/camps")
    assert camps.status_code == 200
    camp_titles = [c["title"] for c in camps.json()]
    assert "Active Camp" in camp_titles
    assert "Cancelled Camp" not in camp_titles
    assert "Inactive Camp" not in camp_titles
    assert "Expired Camp" not in camp_titles

    workshops = await client.get("/patient/community/workshops")
    assert workshops.status_code == 200
    assert [w["title"] for w in workshops.json()] == ["Active Workshop"]

    events = await client.get("/patient/community/events")
    assert events.status_code == 200
    assert events.json() == []


@pytest.mark.asyncio
async def test_get_community_program_by_id(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    program = _make_program(db_session, program_type="health_workshop", title="Wellness Workshop")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.get(f"/patient/community/programs/{program.id}")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["id"] == str(program.id)
    assert data["type"] == "health_workshop"
    assert data["title"] == "Wellness Workshop"
    assert data["dateLabel"]
    assert data["scheduleLabel"]
    assert data["topics"] == ["screening", "education"]


@pytest.mark.asyncio
async def test_get_community_program_not_found(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.get(f"/patient/community/programs/{uuid.uuid4()}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_community_programs_requires_authentication(client):
    for path in ("/patient/community/camps", "/patient/community/workshops", "/patient/community/events"):
        response = await client.get(path)
        assert response.status_code == 401, f"{path}: {response.status_code}"


@pytest.mark.asyncio
async def test_register_community_program_success(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    program = _make_program(db_session, program_type="medical_camp", title="Camp")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.post(
        "/patient/community/register",
        json={
            "programId": str(program.id),
            "attendeeName": "Patient One",
            "attendeePhone": "+1234567890",
            "attendeeEmail": "patient.one@example.com",
            "notes": "Allergy note.",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "registered"
    assert "registered for camp" in data["message"].lower()


@pytest.mark.asyncio
async def test_register_community_program_duplicate(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    program = _make_program(db_session, program_type="medical_camp", title="Camp")
    db_session.add(
        CommunityRegistration(
            id=uuid.uuid4(),
            program_id=program.id,
            patient_id=patient.id,
            attendee_name="Patient One",
            attendee_phone="+1234567890",
            attendee_email="patient.one@example.com",
        )
    )
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.post(
        "/patient/community/register",
        json={
            "programId": str(program.id),
            "attendeeName": "Patient One",
            "attendeePhone": "+1234567890",
            "attendeeEmail": "patient.one@example.com",
        },
    )
    assert response.status_code == 409, response.text


@pytest.mark.asyncio
async def test_register_community_program_not_active(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    program = _make_program(db_session, program_type="medical_camp", status="cancelled", title="Camp")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.post(
        "/patient/community/register",
        json={
            "programId": str(program.id),
            "attendeeName": "Patient One",
            "attendeePhone": "+1234567890",
            "attendeeEmail": "patient.one@example.com",
        },
    )
    assert response.status_code == 409, response.text


@pytest.mark.asyncio
async def test_register_community_program_requires_auth(client, db_session):
    program = _make_program(db_session, program_type="medical_camp", title="Camp")
    await db_session.flush()
    await db_session.commit()

    response = await client.post(
        "/patient/community/register",
        json={
            "programId": str(program.id),
            "attendeeName": "Patient One",
            "attendeePhone": "+1234567890",
            "attendeeEmail": "patient.one@example.com",
        },
    )
    assert response.status_code == 401


# ---------------- Doctor/staff program management ----------------


@pytest.mark.asyncio
async def test_doctor_create_community_program(client, db_session):
    doctor = _make_user(db_session, "d@example.com", "doctor", "Dr. Jane", password="SecurePass123")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "doctor", "d@example.com", "SecurePass123")
    await db_session.close()

    now = datetime.now(timezone.utc)
    response = await client.post(
        "/doctor/community/programs",
        json={
            "title": "New Health Camp",
            "programType": "medical_camp",
            "organizer": "Health Org",
            "description": "Free screening camp.",
            "location": "City Hall",
            "startsAt": (now + timedelta(days=10)).isoformat(),
            "endsAt": (now + timedelta(days=11)).isoformat(),
            "seatsTotal": 30,
            "topics": ["screening"],
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["title"] == "New Health Camp"
    assert data["type"] == "medical_camp"
    assert data["status"] == "active"
    assert data["seatsInfo"] == "30 of 30 seats available"


@pytest.mark.asyncio
async def test_doctor_create_program_invalid_type(client, db_session):
    doctor = _make_user(db_session, "d@example.com", "doctor", "Dr. Jane", password="SecurePass123")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "doctor", "d@example.com", "SecurePass123")
    await db_session.close()

    response = await client.post(
        "/doctor/community/programs",
        json={
            "title": "X",
            "programType": "not_a_type",
            "organizer": "Org",
            "description": "desc",
            "location": "Loc",
            "startsAt": datetime.now(timezone.utc).isoformat(),
            "endsAt": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_doctor_update_community_program(client, db_session):
    doctor = _make_user(db_session, "d@example.com", "doctor", "Dr. Jane", password="SecurePass123")
    program = _make_program(
        db_session, program_type="medical_camp", title="Old Title", created_by=doctor
    )
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "doctor", "d@example.com", "SecurePass123")
    await db_session.close()

    response = await client.patch(
        f"/doctor/community/programs/{program.id}",
        json={"title": "New Title", "status": "cancelled"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["title"] == "New Title"
    assert data["status"] == "cancelled"


@pytest.mark.asyncio
async def test_doctor_cancel_community_program(client, db_session):
    doctor = _make_user(db_session, "d@example.com", "doctor", "Dr. Jane", password="SecurePass123")
    program = _make_program(
        db_session, program_type="medical_camp", title="Camp", created_by=doctor
    )
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "doctor", "d@example.com", "SecurePass123")
    await db_session.close()

    response = await client.delete(f"/doctor/community/programs/{program.id}")
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_doctor_program_management_forbids_patient(client, db_session):
    patient = _make_user(db_session, "p@example.com", "patient", "Patient")
    program = _make_program(db_session, program_type="medical_camp", title="Camp")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.post(
        "/doctor/community/programs",
        json={
            "title": "X",
            "programType": "medical_camp",
            "organizer": "Org",
            "description": "d",
            "location": "l",
            "startsAt": datetime.now(timezone.utc).isoformat(),
            "endsAt": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert response.status_code == 403, response.text


# ---------------- Community program security ----------------


@pytest.mark.asyncio
async def test_doctor_cannot_update_other_doctors_program(client, db_session):
    doctor_a = _make_user(db_session, "dr.a@example.com", "doctor", "Dr. A", password="SecurePass123")
    doctor_b = _make_user(db_session, "dr.b@example.com", "doctor", "Dr. B", password="SecurePass123")
    program = _make_program(db_session, program_type="medical_camp", title="A's Camp", created_by=doctor_a)
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "doctor", "dr.b@example.com", "SecurePass123")
    await db_session.close()

    response = await client.patch(
        f"/doctor/community/programs/{program.id}",
        json={"title": "Hijacked"},
    )
    assert response.status_code == 403, response.text


@pytest.mark.asyncio
async def test_doctor_cannot_cancel_other_doctors_program(client, db_session):
    doctor_a = _make_user(db_session, "dr.a@example.com", "doctor", "Dr. A", password="SecurePass123")
    doctor_b = _make_user(db_session, "dr.b@example.com", "doctor", "Dr. B", password="SecurePass123")
    program = _make_program(db_session, program_type="medical_camp", title="A's Camp", created_by=doctor_a)
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "doctor", "dr.b@example.com", "SecurePass123")
    await db_session.close()

    response = await client.delete(f"/doctor/community/programs/{program.id}")
    assert response.status_code == 403, response.text


@pytest.mark.asyncio
async def test_registration_stops_at_seat_limit(client, db_session):
    program = _make_program(
        db_session,
        program_type="medical_camp",
        title="Limited Camp",
        seats_total=1,
        seats_available=1,
    )
    _make_user(db_session, "p2@example.com", "patient", "Patient Two")
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    first = await client.post(
        "/patient/community/register",
        json={
            "programId": str(program.id),
            "attendeeName": "Patient One",
            "attendeePhone": "+1234567890",
            "attendeeEmail": "p@example.com",
        },
    )
    assert first.status_code == 200, first.text

    await _register_and_login(client, "patient", "p2@example.com", "Password123")
    second = await client.post(
        "/patient/community/register",
        json={
            "programId": str(program.id),
            "attendeeName": "Patient Two",
            "attendeePhone": "+1234567891",
            "attendeeEmail": "p2@example.com",
        },
    )
    assert second.status_code == 409, second.text


@pytest.mark.asyncio
async def test_registration_rejects_expired_program(client, db_session):
    _make_user(db_session, "p@example.com", "patient", "Patient")
    now = datetime.now(timezone.utc)
    program = _make_program(
        db_session,
        program_type="medical_camp",
        title="Expired Camp",
        starts_at=now - timedelta(days=2),
        ends_at=now - timedelta(days=1),
    )
    await db_session.flush()
    await db_session.commit()

    await _register_and_login(client, "patient", "p@example.com", "Password123")
    await db_session.close()

    response = await client.post(
        "/patient/community/register",
        json={
            "programId": str(program.id),
            "attendeeName": "Patient One",
            "attendeePhone": "+1234567890",
            "attendeeEmail": "p@example.com",
        },
    )
    assert response.status_code == 409, response.text


@pytest.mark.asyncio
async def test_concurrent_registration_does_not_oversubscribe(client, db_session):
    """Concurrent registrations against a small-seat program must not oversubscribe."""
    seats = 3
    num_patients = 10

    for i in range(num_patients):
        _make_user(
            db_session,
            f"conc{i}@example.com",
            "patient",
            f"Conc Patient {i}",
            password="Password123",
        )
    program = _make_program(
        db_session,
        program_type="health_workshop",
        title="Concurrent Camp",
        seats_total=seats,
        seats_available=seats,
    )
    await db_session.flush()
    await db_session.commit()
    await db_session.close()

    from httpx import ASGITransport, AsyncClient

    from app.core.database import AsyncSessionLocal

    async def register_one(idx: int):
        ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
        try:
            login = await ac.post(
                "/patient/auth/login",
                json={"email": f"conc{idx}@example.com", "password": "Password123"},
            )
            assert login.status_code == 200, login.text
            return await ac.post(
                "/patient/community/register",
                json={
                    "programId": str(program.id),
                    "attendeeName": f"Conc Patient {idx}",
                    "attendeePhone": "+1234567890",
                    "attendeeEmail": f"conc{idx}@example.com",
                },
            )
        finally:
            await ac.aclose()

    responses = await asyncio.gather(*(register_one(i) for i in range(num_patients)))
    statuses = [r.status_code for r in responses]
    assert statuses.count(200) == seats, statuses
    assert statuses.count(409) == num_patients - seats, statuses

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(CommunityProgram).where(CommunityProgram.id == program.id)
        )
        updated = result.scalar_one()
        assert updated.seats_available == 0, updated.seats_available
        assert updated.seats_available is not None
        assert updated.seats_available >= 0

        result = await session.execute(
            select(CommunityRegistration).where(
                CommunityRegistration.program_id == program.id
            )
        )
        regs = result.scalars().all()
        assert len(regs) == seats, len(regs)
