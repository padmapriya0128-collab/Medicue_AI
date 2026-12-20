import json
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.user import User, MedicalRecord, MedicalReport, Case, Appointment
from app.core.security import hash_password


PATIENT_PASSWORD = "Password123"
DOCTOR_PASSWORD = "DoctorPass123"

PATIENT_REGISTER = {
    "fullName": "Alice Patient",
    "email": "alice.patient@example.com",
    "phone": "+1234567890",
    "password": PATIENT_PASSWORD,
    "confirmPassword": PATIENT_PASSWORD,
}

DOCTOR_REGISTER = {
    "fullName": "Dr. Carol Doctor",
    "email": "carol.doctor@example.com",
    "specialty": "Cardiology",
    "registrationNumber": "REG-CAROL-001",
    "password": DOCTOR_PASSWORD,
}


async def _register_patient(client: AsyncClient, payload=None) -> dict:
    payload = payload or PATIENT_REGISTER
    response = await client.post("/patient/auth/register", json=payload)
    assert response.status_code == 201
    return payload


async def _register_doctor(client: AsyncClient, payload=None) -> dict:
    payload = payload or DOCTOR_REGISTER
    response = await client.post("/doctor/auth/register", json=payload)
    assert response.status_code == 201
    return payload


async def _login_patient(client: AsyncClient) -> None:
    response = await client.post(
        "/patient/auth/login",
        json={"email": PATIENT_REGISTER["email"], "password": PATIENT_PASSWORD},
    )
    assert response.status_code == 200


async def _login_doctor(client: AsyncClient) -> None:
    response = await client.post(
        "/doctor/auth/login",
        json={"email": DOCTOR_REGISTER["email"], "password": DOCTOR_PASSWORD},
    )
    assert response.status_code == 200


async def _user_id(db_session, email: str):
    result = await db_session.execute(select(User).where(User.email == email))
    return result.scalar_one().id


def _record_payload(**overrides) -> dict:
    payload = {
        "recordType": "lab_result",
        "title": "CBC Results",
        "description": "Hemoglobin 13.2 g/dL, WBC 6.1 x10^9/L.",
        "recordedAt": "2026-12-01T09:30:00+00:00",
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_create_and_get_own_medical_record(client: AsyncClient):
    await _register_patient(client)

    response = await client.post("/patient/records", json=_record_payload())
    assert response.status_code == 201
    data = response.json()
    assert data["recordType"] == "lab_result"
    assert data["title"] == "CBC Results"
    assert data["doctorId"] is None

    detail = await client.get(f"/patient/records/{data['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == data["id"]
    assert detail.json()["description"].startswith("Hemoglobin")


@pytest.mark.asyncio
async def test_patient_records_list_is_scoped_to_owner(client: AsyncClient):
    await _register_patient(client)
    created = (await client.post("/patient/records", json=_record_payload())).json()

    await _register_patient(
        client,
        payload={
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.patient@example.com",
        },
    )
    await client.post(
        "/patient/records",
        json=_record_payload(title="Bob's Note", recordType="consultation_note"),
    )

    await _login_patient(client)
    response = await client.get("/patient/records")
    assert response.status_code == 200
    records = response.json()
    assert len(records) == 1
    assert records[0]["id"] == created["id"]
    assert all("Bob" not in record["title"] for record in records)


@pytest.mark.asyncio
async def test_patient_cannot_access_another_patients_record(client: AsyncClient):
    await _register_patient(client)
    record = (await client.post("/patient/records", json=_record_payload())).json()

    await _register_patient(
        client,
        payload={
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.patient@example.com",
        },
    )
    response = await client.get(f"/patient/records/{record['id']}")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_update_own_medical_record(client: AsyncClient):
    await _register_patient(client)
    record = (await client.post("/patient/records", json=_record_payload())).json()

    response = await client.put(
        f"/patient/records/{record['id']}",
        json={
            "title": "CBC Results (Revised)",
            "description": "Hemoglobin 13.5 g/dL.",
            "recordedAt": "2026-12-02T10:00:00+00:00",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "CBC Results (Revised)"
    assert data["description"] == "Hemoglobin 13.5 g/dL."
    assert data["recordedAt"].startswith("2026-12-02")


@pytest.mark.asyncio
async def test_delete_own_medical_record(client: AsyncClient):
    await _register_patient(client)
    record = (await client.post("/patient/records", json=_record_payload())).json()

    response = await client.delete(f"/patient/records/{record['id']}")
    assert response.status_code == 200
    assert "deleted successfully" in response.json()["message"].lower()

    after_delete = await client.get(f"/patient/records/{record['id']}")
    assert after_delete.status_code == 404


@pytest.mark.asyncio
async def test_invalid_record_type_and_missing_record(client: AsyncClient):
    await _register_patient(client)

    invalid = await client.post(
        "/patient/records",
        json=_record_payload(recordType="genetic_sequence"),
    )
    assert invalid.status_code == 422

    missing = await client.get("/patient/records/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_doctor_can_access_records_for_patient_with_case(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    await _register_doctor(client)
    doctor_id = await _user_id(db_session, DOCTOR_REGISTER["email"])

    case = Case(
        patient_id=patient_id,
        doctor_id=doctor_id,
        scan_title="Chest X-ray",
        scan_category="xray",
        submitted_at=datetime.now(timezone.utc),
        status="pending_review",
    )
    db_session.add(case)
    await db_session.commit()

    await _login_patient(client)
    record = (
        await client.post(
            "/patient/records",
            json=_record_payload(doctorId=str(doctor_id)),
        )
    ).json()
    assert record["id"]

    await _login_doctor(client)
    response = await client.get(f"/doctor/records?patientId={patient_id}")
    assert response.status_code == 200
    records = response.json()
    assert len(records) == 1
    assert records[0]["id"] == record["id"]

    detail = await client.get(f"/doctor/records/{record['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == record["id"]


@pytest.mark.asyncio
async def test_doctor_cannot_access_unrelated_patient_records(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    await _register_doctor(client)

    await _login_patient(client)
    record = (
        await client.post("/patient/records", json=_record_payload())
    ).json()
    assert record["id"]

    await _login_doctor(client)
    response = await client.get(f"/doctor/records?patientId={patient_id}")
    assert response.status_code == 403

    detail = await client.get(f"/doctor/records/{record['id']}")
    assert detail.status_code == 403


@pytest.mark.asyncio
async def test_doctor_cannot_access_other_doctors_record_as_patient_record(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    await _register_doctor(client)
    doctor_id = await _user_id(db_session, DOCTOR_REGISTER["email"])

    other_doctor = User(
        email="other.doctor@example.com",
        password_hash=hash_password(DOCTOR_PASSWORD),
        role="doctor",
        full_name="Dr. Other",
        is_active=True,
    )
    db_session.add(other_doctor)
    await db_session.flush()

    record = MedicalRecord(
        patient_id=patient_id,
        doctor_id=other_doctor.id,
        record_type="diagnosis",
        title="Unmanaged Diagnosis",
        description="Belongs to another doctor's care.",
        recorded_at=datetime.now(timezone.utc),
    )
    db_session.add(record)
    await db_session.commit()

    await _login_doctor(client)
    response = await client.get(f"/doctor/records?patientId={patient_id}")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_patient_reports_list_and_detail(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    await _register_doctor(client)
    doctor_id = await _user_id(db_session, DOCTOR_REGISTER["email"])

    report = MedicalReport(
        patient_id=patient_id,
        title="Chest X-ray Summary",
        source_type="ai_summary",
        status="pending_review",
        summary="Mild opacity in the left lower zone.",
        key_findings=["Left lower zone opacity", "No pleural effusion"],
        verified_by_id=doctor_id,
        verified_at=datetime.now(timezone.utc),
    )
    db_session.add(report)
    await db_session.commit()

    await _login_patient(client)
    listed = await client.get("/patient/reports")
    assert listed.status_code == 200
    reports = listed.json()
    assert len(reports) == 1
    assert reports[0]["id"] == str(report.id)
    assert reports[0]["verifiedBy"] == "Dr. Carol Doctor"
    assert reports[0]["keyFindings"] == [
        "Left lower zone opacity",
        "No pleural effusion",
    ]

    detail = await client.get(f"/patient/reports/{report.id}")
    assert detail.status_code == 200
    assert detail.json()["title"] == "Chest X-ray Summary"


@pytest.mark.asyncio
async def test_patient_cannot_access_another_patients_report(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    report = MedicalReport(
        patient_id=patient_id,
        title="Private Report",
        source_type="doctor_verified",
        status="verified",
    )
    db_session.add(report)
    await db_session.commit()

    await _register_patient(
        client,
        payload={
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.patient@example.com",
        },
    )
    response = await client.get(f"/patient/reports/{report.id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_verifying_case_creates_doctor_verified_report(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    await _register_doctor(client)
    doctor_id = await _user_id(db_session, DOCTOR_REGISTER["email"])

    case = Case(
        patient_id=patient_id,
        doctor_id=doctor_id,
        scan_title="Chest X-ray",
        scan_category="xray",
        submitted_at=datetime.now(timezone.utc),
        status="pending_review",
        ai_findings=json.dumps(
            [{"label": "Opacity", "description": "Dense left lower zone opacity"}]
        ),
    )
    db_session.add(case)
    await db_session.commit()

    await _login_doctor(client)
    updated = await client.patch(
        f"/doctor/cases/{case.id}",
        json={"status": "verified"},
    )
    assert updated.status_code == 200

    await _login_patient(client)
    reports = (await client.get("/patient/reports")).json()
    assert len(reports) == 1
    report = reports[0]
    assert report["title"] == "Chest X-ray"
    assert report["sourceType"] == "doctor_verified"
    assert report["status"] == "verified"
    assert report["verifiedBy"] == "Dr. Carol Doctor"
    assert report["keyFindings"] == ["Opacity: Dense left lower zone opacity"]
    assert report["caseId"] == str(case.id)


@pytest.mark.asyncio
async def test_doctor_reports_require_authorization(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    await _register_doctor(client)
    doctor_id = await _user_id(db_session, DOCTOR_REGISTER["email"])

    db_session.add(
        Appointment(
            patient_id=patient_id,
            doctor_id=doctor_id,
            appointment_date=datetime.now(timezone.utc),
            time_slot="10:00",
            consultation_type="in_person",
            status="cancelled",
        )
    )
    db_session.add(
        MedicalReport(
            patient_id=patient_id,
            title="Cancelled Visit Report",
            source_type="uploaded_report",
            status="preliminary",
        )
    )
    await db_session.commit()

    await _login_doctor(client)
    response = await client.get(f"/doctor/reports?patientId={patient_id}")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_patient_dashboard_includes_reports(client: AsyncClient, db_session):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    db_session.add(
        MedicalReport(
            patient_id=patient_id,
            title="Dashboard Report",
            source_type="ai_summary",
            status="preliminary",
        )
    )
    await db_session.commit()

    response = await client.get("/patient/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert len(data["reports"]) == 1
    assert data["reports"][0]["title"] == "Dashboard Report"
    assert "appointments" in data and "profile" in data