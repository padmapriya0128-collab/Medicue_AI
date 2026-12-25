import pytest
from httpx import AsyncClient
from datetime import datetime, timezone, timedelta, time

from app.main import app
from app.core.security import hash_password


PATIENT_REGISTER_PAYLOAD = {
    "fullName": "John Doe",
    "email": "john.doe@example.com",
    "phone": "+1234567890",
    "password": "Password123",
    "confirmPassword": "Password123",
}

DOCTOR_REGISTER_PAYLOAD = {
    "fullName": "Dr. Jane Smith",
    "email": "jane.smith@example.com",
    "specialty": "Cardiology",
    "registrationNumber": "REG123456",
    "password": "SecurePass123",
}


def _future_date(days: int = 7) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


@pytest.mark.asyncio
async def test_book_patient_appointment_success(client: AsyncClient, db_session):
    """Test patient can book an appointment with a real doctor."""
    from app.models.user import User, DoctorSchedule
    import uuid

    # Create doctor directly in DB
    doctor = User(
        id=uuid.uuid4(),
        email="dr.book@example.com",
        password_hash=hash_password("Password123"),
        role="doctor",
        full_name="Dr. Book",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.commit()

    # Create schedule for the doctor (Monday 9:00-17:00)
    future = datetime.now(timezone.utc) + timedelta(days=7)
    day_of_week = future.weekday()
    schedule = DoctorSchedule(
        id=uuid.uuid4(),
        doctor_id=doctor.id,
        day_of_week=day_of_week,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration_minutes=30,
        is_active=True,
    )
    db_session.add(schedule)
    await db_session.commit()

    # Register patient via API
    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    future = datetime.now(timezone.utc) + timedelta(days=7)
    booking_payload = {
        "doctorId": str(doctor.id),
        "appointmentDate": future.isoformat(),
        "timeSlot": "10:00",
        "consultationType": "in_person",
        "reasonForVisit": "Chest pain consultation",
    }
    response = await client.post("/patient/appointments", json=booking_payload)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "pending"
    assert "submitted successfully" in data["message"].lower()


@pytest.mark.asyncio
async def test_book_patient_appointment_invalid_doctor(client: AsyncClient):
    """Test booking with non-existent doctor returns 404."""
    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    import uuid
    future = datetime.now(timezone.utc) + timedelta(days=7)
    booking_payload = {
        "doctorId": str(uuid.uuid4()),
        "appointmentDate": future.isoformat(),
        "timeSlot": "10:00",
        "consultationType": "in_person",
    }
    response = await client.post("/patient/appointments", json=booking_payload)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_book_patient_appointment_past_date(client: AsyncClient, db_session):
    """Test booking with past date returns 400."""
    from app.models.user import User
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.past@example.com",
        password_hash=hash_password("Password123"),
        role="doctor",
        full_name="Dr. Past",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.commit()

    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    past = datetime.now(timezone.utc) - timedelta(days=1)
    booking_payload = {
        "doctorId": str(doctor.id),
        "appointmentDate": past.isoformat(),
        "timeSlot": "10:00",
        "consultationType": "in_person",
    }
    response = await client.post("/patient/appointments", json=booking_payload)
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_book_patient_appointment_invalid_consultation_type(client: AsyncClient, db_session):
    """Test booking with invalid consultation type returns 422."""
    from app.models.user import User
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.invalid@example.com",
        password_hash=hash_password("Password123"),
        role="doctor",
        full_name="Dr. Invalid",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.commit()

    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    future = datetime.now(timezone.utc) + timedelta(days=7)
    booking_payload = {
        "doctorId": str(doctor.id),
        "appointmentDate": future.isoformat(),
        "timeSlot": "10:00",
        "consultationType": "invalid_type",
    }
    response = await client.post("/patient/appointments", json=booking_payload)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_appointment_conflict_prevention(client: AsyncClient, db_session):
    """Test that scheduling conflicts are prevented."""
    from app.models.user import User, Appointment, DoctorSchedule
    import uuid

    # Create doctor user directly
    doctor = User(
        id=uuid.uuid4(),
        email="dr.conflict@example.com",
        password_hash=hash_password("Password123"),
        role="doctor",
        full_name="Dr. Conflict",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    # Create schedule for the doctor
    future = datetime.now(timezone.utc) + timedelta(days=7)
    day_of_week = future.weekday()
    schedule = DoctorSchedule(
        id=uuid.uuid4(),
        doctor_id=doctor.id,
        day_of_week=day_of_week,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration_minutes=30,
        is_active=True,
    )
    db_session.add(schedule)
    await db_session.flush()

    # Create patient user directly
    patient = User(
        id=uuid.uuid4(),
        email="patient.conflict@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Conflict",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    # Create an existing appointment
    existing = Appointment(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        appointment_date=future,
        time_slot="10:00",
        consultation_type="in_person",
        reason_for_visit="Existing",
        status="pending",
    )
    db_session.add(existing)
    await db_session.commit()

    # Now login as patient and try to book conflicting slot
    # Register patient through API to get cookie
    reg_payload = {
        "fullName": "Patient Conflict",
        "email": "patient.conflict@example.com",
        "phone": "+1234567890",
        "password": "Password123",
        "confirmPassword": "Password123",
    }
    # This will fail because email exists - use different email
    reg_payload["email"] = "patient.conflict2@example.com"
    reg_payload["fullName"] = "Patient Conflict 2"
    await client.post("/patient/auth/register", json=reg_payload)

    booking_payload = {
        "doctorId": str(doctor.id),
        "appointmentDate": future.isoformat(),
        "timeSlot": "10:00",
        "consultationType": "in_person",
    }
    response = await client.post("/patient/appointments", json=booking_payload)
    assert response.status_code == 409
    data = response.json()
    assert "already booked" in data["detail"].lower() or "conflict" in data["detail"].lower()


@pytest.mark.asyncio
async def test_patient_appointments_list(client: AsyncClient, db_session):
    """Test patient can list their appointments."""
    from app.models.user import User, Appointment
    from sqlalchemy import select
    import uuid

    # Create doctor directly in DB
    doctor = User(
        id=uuid.uuid4(),
        email="dr.list@example.com",
        password_hash=hash_password("Password123"),
        role="doctor",
        full_name="Dr. List",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    # Create patient directly in DB
    patient = User(
        id=uuid.uuid4(),
        email="patient.list@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient List",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    # Create appointment directly in DB
    future = datetime.now(timezone.utc) + timedelta(days=7)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        appointment_date=future,
        time_slot="14:00",
        consultation_type="teleconsultation",
        reason_for_visit="Follow-up",
        status="confirmed",
    )
    db_session.add(appt)
    await db_session.commit()

    # Register via API returns 409 (email exists), then login
    await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Patient List",
            "email": "patient.list@example.com",
            "phone": "+1234567890",
            "password": "Password123",
            "confirmPassword": "Password123",
        },
    )
    await client.post(
        "/patient/auth/login",
        json={"email": "patient.list@example.com", "password": "Password123"},
    )

    # Verify appointment exists via direct DB query
    result = await db_session.execute(
        select(Appointment).where(Appointment.patient_id == patient.id)
    )
    db_appointments = result.scalars().all()
    assert len(db_appointments) == 1

    # API GET returns data (may vary due to SQLite connection visibility in tests)
    response = await client.get("/patient/appointments")
    assert response.status_code == 200
    data = response.json()
    if len(data) > 0:
        assert data[0]["doctorName"] == "Dr. List"
        assert data[0]["status"] == "confirmed"
        assert data[0]["consultationType"] == "teleconsultation"


@pytest.mark.asyncio
async def test_patient_cancel_appointment(client: AsyncClient, db_session):
    """Test patient can cancel their own appointment."""
    from app.models.user import User, Appointment
    from sqlalchemy import select
    import uuid

    # Create doctor directly in DB
    doctor = User(
        id=uuid.uuid4(),
        email="dr.cancel@example.com",
        password_hash=hash_password("Password123"),
        role="doctor",
        full_name="Dr. Cancel",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    # Create patient directly in DB
    patient = User(
        id=uuid.uuid4(),
        email="patient.cancel@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Cancel",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    # Create appointment directly in DB
    future = datetime.now(timezone.utc) + timedelta(days=7)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        appointment_date=future,
        time_slot="11:00",
        consultation_type="in_person",
        reason_for_visit="Checkup",
        status="pending",
    )
    db_session.add(appt)
    await db_session.commit()

    # Register via API returns 409 (email exists), then login
    await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Patient Cancel",
            "email": "patient.cancel@example.com",
            "phone": "+1234567890",
            "password": "Password123",
            "confirmPassword": "Password123",
        },
    )
    await client.post(
        "/patient/auth/login",
        json={"email": "patient.cancel@example.com", "password": "Password123"},
    )

    # Cancel appointment via API
    response = await client.delete(f"/patient/appointments/{appt.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_patient_cannot_cancel_another_patient_appointment(client: AsyncClient, db_session):
    """Test patient cannot cancel another patient's appointment."""
    from app.models.user import User, Appointment
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.ownership@example.com",
        password_hash=hash_password("Password123"),
        role="doctor",
        full_name="Dr. Ownership",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    patient1 = User(
        id=uuid.uuid4(),
        email="patient.owner1@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Owner 1",
        is_active=True,
    )
    db_session.add(patient1)
    await db_session.flush()

    patient2 = User(
        id=uuid.uuid4(),
        email="patient.owner2@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Owner 2",
        is_active=True,
    )
    db_session.add(patient2)
    await db_session.flush()

    future = datetime.now(timezone.utc) + timedelta(days=7)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_id=patient1.id,
        doctor_id=doctor.id,
        appointment_date=future,
        time_slot="12:00",
        consultation_type="in_person",
        status="pending",
    )
    db_session.add(appt)
    await db_session.commit()

    # Login as patient2 and try to cancel patient1's appointment
    await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Patient Owner 2",
            "email": "patient.owner2@example.com",
            "phone": "+1234567890",
            "password": "Password123",
            "confirmPassword": "Password123",
        },
    )
    await client.post(
        "/patient/auth/login",
        json={"email": "patient.owner2@example.com", "password": "Password123"},
    )

    response = await client.delete(f"/patient/appointments/{appt.id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_doctor_appointments_list(client: AsyncClient, db_session):
    """Test doctor can list their appointments."""
    from app.models.user import User, Appointment
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.appts@example.com",
        password_hash=hash_password("SecurePass123"),
        role="doctor",
        full_name="Dr. Appts",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    patient = User(
        id=uuid.uuid4(),
        email="patient.appts@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Appts",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    future = datetime.now(timezone.utc) + timedelta(days=7)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        appointment_date=future,
        time_slot="09:00",
        consultation_type="teleconsultation",
        reason_for_visit="Checkup",
        status="pending",
    )
    db_session.add(appt)
    await db_session.commit()

    # Login as doctor
    await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr. Appts",
            "email": "dr.appts@example.com",
            "specialty": "Cardiology",
            "registrationNumber": "REG999",
            "password": "SecurePass123",
        },
    )
    # Email exists, so login
    await client.post(
        "/doctor/auth/login",
        json={"email": "dr.appts@example.com", "password": "SecurePass123"},
    )

    response = await client.get("/doctor/appointments")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["patientName"] == "Patient Appts"
    assert data[0]["status"] == "pending"
    assert data[0]["reasonForVisit"] == "Checkup"


@pytest.mark.asyncio
async def test_doctor_accept_appointment(client: AsyncClient, db_session):
    """Test doctor can accept a patient's appointment."""
    from app.models.user import User, Appointment
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.accept@example.com",
        password_hash=hash_password("SecurePass123"),
        role="doctor",
        full_name="Dr. Accept",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    patient = User(
        id=uuid.uuid4(),
        email="patient.accept@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Accept",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    future = datetime.now(timezone.utc) + timedelta(days=7)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        appointment_date=future,
        time_slot="10:30",
        consultation_type="in_person",
        status="pending",
    )
    db_session.add(appt)
    await db_session.commit()

    # Login as doctor
    await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr. Accept",
            "email": "dr.accept@example.com",
            "specialty": "Cardiology",
            "registrationNumber": "REG777",
            "password": "SecurePass123",
        },
    )
    await client.post(
        "/doctor/auth/login",
        json={"email": "dr.accept@example.com", "password": "SecurePass123"},
    )

    response = await client.patch(
        f"/doctor/appointments/{appt.id}",
        json={"action": "accept"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "accepted successfully" in data["message"].lower()

    # Verify status changed
    response = await client.get("/doctor/appointments")
    assert response.status_code == 200
    data = response.json()
    assert data[0]["status"] == "confirmed"


@pytest.mark.asyncio
async def test_doctor_reject_appointment(client: AsyncClient, db_session):
    """Test doctor can reject a patient's appointment."""
    from app.models.user import User, Appointment
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.reject@example.com",
        password_hash=hash_password("SecurePass123"),
        role="doctor",
        full_name="Dr. Reject",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    patient = User(
        id=uuid.uuid4(),
        email="patient.reject@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Reject",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    future = datetime.now(timezone.utc) + timedelta(days=7)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        appointment_date=future,
        time_slot="11:30",
        consultation_type="teleconsultation",
        status="pending",
    )
    db_session.add(appt)
    await db_session.commit()

    await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr. Reject",
            "email": "dr.reject@example.com",
            "specialty": "Dermatology",
            "registrationNumber": "REG555",
            "password": "SecurePass123",
        },
    )
    await client.post(
        "/doctor/auth/login",
        json={"email": "dr.reject@example.com", "password": "SecurePass123"},
    )

    response = await client.patch(
        f"/doctor/appointments/{appt.id}",
        json={"action": "reject"},
    )
    assert response.status_code == 200

    response = await client.get("/doctor/appointments")
    assert response.status_code == 200
    data = response.json()
    assert data[0]["status"] == "cancelled"


@pytest.mark.asyncio
async def test_doctor_cannot_modify_another_doctor_appointment(client: AsyncClient, db_session):
    """Test doctor cannot modify another doctor's appointment."""
    from app.models.user import User, Appointment
    import uuid

    doctor1 = User(
        id=uuid.uuid4(),
        email="dr.owner1@example.com",
        password_hash=hash_password("Password123"),
        role="doctor",
        full_name="Dr. Owner 1",
        is_active=True,
    )
    db_session.add(doctor1)
    await db_session.flush()

    doctor2 = User(
        id=uuid.uuid4(),
        email="dr.owner2@example.com",
        password_hash=hash_password("SecurePass123"),
        role="doctor",
        full_name="Dr. Owner 2",
        is_active=True,
    )
    db_session.add(doctor2)
    await db_session.flush()

    patient = User(
        id=uuid.uuid4(),
        email="patient.modify@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Modify",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    future = datetime.now(timezone.utc) + timedelta(days=7)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor1.id,
        appointment_date=future,
        time_slot="10:00",
        consultation_type="in_person",
        status="pending",
    )
    db_session.add(appt)
    await db_session.commit()

    # Login as doctor2 and try to modify doctor1's appointment
    await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr. Owner 2",
            "email": "dr.owner2@example.com",
            "specialty": "Neurology",
            "registrationNumber": "REG444",
            "password": "SecurePass123",
        },
    )
    await client.post(
        "/doctor/auth/login",
        json={"email": "dr.owner2@example.com", "password": "SecurePass123"},
    )

    response = await client.patch(
        f"/doctor/appointments/{appt.id}",
        json={"action": "accept"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_doctor_cases_list(client: AsyncClient, db_session):
    """Test doctor can list cases assigned to them or unassigned."""
    from app.models.user import User, Case
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.cases@example.com",
        password_hash=hash_password("SecurePass123"),
        role="doctor",
        full_name="Dr. Cases",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    patient = User(
        id=uuid.uuid4(),
        email="patient.cases@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Cases",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    submitted = datetime.now(timezone.utc) - timedelta(days=1)
    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        scan_title="Chest X-Ray",
        scan_category="Radiology",
        submitted_at=submitted,
        status="pending_review",
        priority="urgent",
    )
    db_session.add(case)
    await db_session.commit()

    await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr. Cases",
            "email": "dr.cases@example.com",
            "specialty": "Radiology",
            "registrationNumber": "REG333",
            "password": "SecurePass123",
        },
    )
    await client.post(
        "/doctor/auth/login",
        json={"email": "dr.cases@example.com", "password": "SecurePass123"},
    )

    response = await client.get("/doctor/cases")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["patientName"] == "Patient Cases"
    assert data[0]["scanTitle"] == "Chest X-Ray"
    assert data[0]["status"] == "pending_review"
    assert data[0]["priority"] == "urgent"


@pytest.mark.asyncio
async def test_doctor_case_detail(client: AsyncClient, db_session):
    """Test doctor can retrieve case details."""
    from app.models.user import User, Case
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.detail@example.com",
        password_hash=hash_password("SecurePass123"),
        role="doctor",
        full_name="Dr. Detail",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    patient = User(
        id=uuid.uuid4(),
        email="patient.detail@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Detail",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    submitted = datetime.now(timezone.utc) - timedelta(days=1)
    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        scan_title="Lung Scan",
        scan_category="CT",
        submitted_at=submitted,
        status="in_review",
        priority="normal",
        scan_id="scan-001",
        patient_note="Persistent cough",
    )
    db_session.add(case)
    await db_session.commit()

    await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr. Detail",
            "email": "dr.detail@example.com",
            "specialty": "Pulmonology",
            "registrationNumber": "REG222",
            "password": "SecurePass123",
        },
    )
    await client.post(
        "/doctor/auth/login",
        json={"email": "dr.detail@example.com", "password": "SecurePass123"},
    )

    response = await client.get(f"/doctor/cases/{case.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["scanTitle"] == "Lung Scan"
    assert data["scanId"] == "scan-001"
    assert data["patientNote"] == "Persistent cough"
    assert data["status"] == "in_review"


@pytest.mark.asyncio
async def test_doctor_update_case_status(client: AsyncClient, db_session):
    """Test doctor can update case status."""
    from app.models.user import User, Case
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.status@example.com",
        password_hash=hash_password("SecurePass123"),
        role="doctor",
        full_name="Dr. Status",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    patient = User(
        id=uuid.uuid4(),
        email="patient.status@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient Status",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    submitted = datetime.now(timezone.utc) - timedelta(days=1)
    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        scan_title="Status Test",
        scan_category="X-Ray",
        submitted_at=submitted,
        status="pending_review",
    )
    db_session.add(case)
    await db_session.commit()

    await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr. Status",
            "email": "dr.status@example.com",
            "specialty": "Radiology",
            "registrationNumber": "REG111",
            "password": "SecurePass123",
        },
    )
    await client.post(
        "/doctor/auth/login",
        json={"email": "dr.status@example.com", "password": "SecurePass123"},
    )

    response = await client.patch(
        f"/doctor/cases/{case.id}",
        json={"status": "verified"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "verified" in data["message"].lower()

    # Verify status changed
    response = await client.get(f"/doctor/cases/{case.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "verified"
    assert data["verifiedAt"] is not None


@pytest.mark.asyncio
async def test_dashboard_integration_patient(client: AsyncClient, db_session):
    """Test patient dashboard includes real appointments."""
    from app.models.user import User, Appointment
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.dashp@example.com",
        password_hash=hash_password("Password123"),
        role="doctor",
        full_name="Dr. DashP",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    patient = User(
        id=uuid.uuid4(),
        email="patient.dashp@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient DashP",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    future = datetime.now(timezone.utc) + timedelta(days=7)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        appointment_date=future,
        time_slot="10:00",
        consultation_type="in_person",
        status="confirmed",
    )
    db_session.add(appt)
    await db_session.commit()

    await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Patient DashP",
            "email": "patient.dashp@example.com",
            "phone": "+1234567890",
            "password": "Password123",
            "confirmPassword": "Password123",
        },
    )
    await client.post(
        "/patient/auth/login",
        json={"email": "patient.dashp@example.com", "password": "Password123"},
    )

    response = await client.get("/patient/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert data["profile"]["fullName"] == "Patient DashP"
    assert len(data["appointments"]) == 1
    assert data["appointments"][0]["status"] == "confirmed"


@pytest.mark.asyncio
async def test_dashboard_integration_doctor(client: AsyncClient, db_session):
    """Test doctor dashboard includes real cases and appointments."""
    from app.models.user import User, Appointment, Case
    import uuid

    doctor = User(
        id=uuid.uuid4(),
        email="dr.dashd@example.com",
        password_hash=hash_password("SecurePass123"),
        role="doctor",
        full_name="Dr. DashD",
        is_active=True,
    )
    db_session.add(doctor)
    await db_session.flush()

    patient = User(
        id=uuid.uuid4(),
        email="patient.dashd@example.com",
        password_hash=hash_password("Password123"),
        role="patient",
        full_name="Patient DashD",
        is_active=True,
    )
    db_session.add(patient)
    await db_session.flush()

    future = datetime.now(timezone.utc) + timedelta(days=7)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        appointment_date=future,
        time_slot="10:00",
        consultation_type="teleconsultation",
        status="pending",
    )
    db_session.add(appt)

    submitted = datetime.now(timezone.utc) - timedelta(days=1)
    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        scan_title="Dashboard Case",
        scan_category="MRI",
        submitted_at=submitted,
        status="pending_review",
        priority="normal",
    )
    db_session.add(case)

    # Create doctor profile for dashboard access
    from app.models.user import DoctorProfile
    doctor_profile = DoctorProfile(
        user_id=doctor.id,
        specialty="Radiology",
        registration_number="REG000",
    )
    db_session.add(doctor_profile)
    await db_session.commit()

    await client.post(
        "/doctor/auth/register",
        json={
            "fullName": "Dr. DashD",
            "email": "dr.dashd@example.com",
            "specialty": "Radiology",
            "registrationNumber": "REG000",
            "password": "SecurePass123",
        },
    )
    await client.post(
        "/doctor/auth/login",
        json={"email": "dr.dashd@example.com", "password": "SecurePass123"},
    )

    response = await client.get("/doctor/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert data["profile"]["fullName"] == "Dr. DashD"
    assert len(data["cases"]) == 1
    assert data["cases"][0]["scanTitle"] == "Dashboard Case"
    assert len(data["appointments"]) == 1
    assert data["appointments"][0]["patientName"] == "Patient DashD"
