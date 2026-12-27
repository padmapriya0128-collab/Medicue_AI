import uuid
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient

from app.core.security import hash_password
from app.main import app
from app.models.user import (
    AIAnalysis,
    Appointment,
    Case,
    DoctorAssessment,
    DoctorReviewRequest,
    MedicalReport,
    Scan,
    User,
)

PATIENT_PAYLOAD = {
    "fullName": "Patient One",
    "email": "patient.one@example.com",
    "phone": "+1234567890",
    "password": "Password123",
    "confirmPassword": "Password123",
}

DOCTOR_PAYLOAD = {
    "fullName": "Dr. Reviewer",
    "email": "dr.reviewer@example.com",
    "specialty": "Radiology",
    "registrationNumber": "REG000001",
    "password": "SecurePass123",
}


def _register_patient(client: AsyncClient, payload=PATIENT_PAYLOAD):
    return client.post("/patient/auth/register", json=payload)


def _login_patient(client: AsyncClient, email=PATIENT_PAYLOAD["email"], password=PATIENT_PAYLOAD["password"]):
    return client.post(
        "/patient/auth/login",
        json={"email": email, "password": password},
    )


def _login_doctor(client: AsyncClient, email=DOCTOR_PAYLOAD["email"], password=DOCTOR_PAYLOAD["password"]):
    return client.post(
        "/doctor/auth/login",
        json={"email": email, "password": password},
    )


async def _make_patient(db_session, email="patient.one@example.com", full_name="Scan Owner"):
    user = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password("Password123"),
        role="patient",
        full_name=full_name,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    await db_session.commit()
    return user


async def _make_doctor(db_session, email="dr.reviewer@example.com", full_name="Dr Reviewer"):
    user = User(
        id=uuid.uuid4(),
        email=email,
        role="doctor",
        full_name=full_name,
        is_active=True,
        password_hash=hash_password("SecurePass123"),
    )
    db_session.add(user)
    await db_session.flush()
    await db_session.commit()
    return user


async def _make_scan(db_session, patient, scan_id=None, category="Chest X-Ray", status="processed"):
    scan = Scan(
        id=scan_id or uuid.uuid4(),
        patient_id=patient.id,
        title=f"Scan {category}",
        scan_category=category,
        storage_key=f"patients/{patient.id}/scans/{uuid.uuid4()}.png",
        processed_storage_key=f"patients/{patient.id}/processed/{uuid.uuid4()}.png",
        file_format="png",
        mime_type="image/png",
        original_filename=f"scan-{uuid.uuid4()}.png",
        file_size_bytes=1024,
        width=512,
        height=512,
        processing_status=status,
    )
    db_session.add(scan)
    await db_session.flush()
    await db_session.commit()
    return scan


async def _make_analysis(
    db_session,
    scan,
    patient=None,
    status="completed",
    findings="Likely normal findings.",
    predicted="No Finding",
    confidence_values=None,
):
    analysis = AIAnalysis(
        id=uuid.uuid4(),
        scan_id=scan.id,
        patient_id=(patient.id if patient is not None else scan.patient_id),
        model_identifier="test-model",
        model_version="1.0",
        status=status,
        predicted_class=predicted,
        confidence=0.9,
        confidence_values=confidence_values,
        findings=findings,
        error_message=None,
    )
    db_session.add(analysis)
    await db_session.flush()
    await db_session.commit()
    return analysis


async def _make_report(db_session, patient, scan, title="Chest X-Ray Report"):
    report = MedicalReport(
        id=uuid.uuid4(),
        patient_id=patient.id,
        case_id=None,
        scan_id=str(scan.id),
        title=title,
        source_type="doctor_verified",
        status="verified",
        summary="The heart size is within normal limits.",
        key_findings=[{"label": "Heart size", "value": "Normal"}],
        doctor_notes="No acute findings.",
        verified_by=None,
    )
    db_session.add(report)
    await db_session.flush()
    await db_session.commit()
    return report


@pytest.fixture
def fake_llm():
    from app.ai.llm import get_llm_service

    class StubLLM:
        async def generate(self, messages):
            return (
                "The heart size is described as normal. "
                "No acute findings were reported.\n\n"
                "```json\n"
                "{\n"
                '  "simplifiedOverview": "Your heart size is normal, and no urgent problems were found.",\n'
                '  "termBreakdowns": [\n'
                '    {"medicalTerm": "Heart size", "plainExplanation": "How big the heart appears on the X-ray."}\n'
                "  ],\n"
                '  "questionsForDoctor": ["Do I need any follow-up?"]\n'
                "}\n"
                "```"
            )

    stub = StubLLM()
    app.dependency_overrides[get_llm_service] = lambda: stub
    try:
        yield stub
    finally:
        app.dependency_overrides.pop(get_llm_service, None)


# ---- Patient review requests ----

@pytest.mark.asyncio
async def test_patient_create_review_request_success(client, db_session):
    patient = await _make_patient(db_session)
    scan = await _make_scan(db_session, patient)
    analysis = await _make_analysis(db_session, scan)

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)

    response = await client.post(
        "/patient/review-requests",
        json={"scanId": str(scan.id), "patientNote": "Please check the opacity."},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["status"] == "pending"
    assert data["scanId"] == str(scan.id)
    assert data["analysisId"] == str(analysis.id)
    assert data["patientNote"] == "Please check the opacity."
    assert data["doctorId"] is None


@pytest.mark.asyncio
async def test_patient_create_review_request_requires_ai_analysis(client, db_session):
    patient = await _make_patient(db_session)
    scan = await _make_scan(db_session, patient)

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)

    response = await client.post(
        "/patient/review-requests",
        json={"scanId": str(scan.id)},
    )
    assert response.status_code == 409, response.text
    assert "no ai analysis" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_patient_create_review_request_duplicate_active(client, db_session):
    patient = await _make_patient(db_session)
    scan = await _make_scan(db_session, patient)
    await _make_analysis(db_session, scan)

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)

    first = await client.post(
        "/patient/review-requests",
        json={"scanId": str(scan.id)},
    )
    assert first.status_code == 201

    second = await client.post(
        "/patient/review-requests",
        json={"scanId": str(scan.id)},
    )
    assert second.status_code == 409, second.text
    assert "active" in second.json()["detail"].lower()


@pytest.mark.asyncio
async def test_patient_create_review_request_ownership(client, db_session):
    owner = await _make_patient(db_session, email="owner@example.com")
    other = await _make_patient(db_session, email="other@example.com")
    scan = await _make_scan(db_session, owner)
    await _make_analysis(db_session, scan)

    await db_session.close()
    await _register_patient(client, {**PATIENT_PAYLOAD, "email": "other@example.com"})
    await db_session.close()
    await _login_patient(client, email="other@example.com")

    response = await client.post(
        "/patient/review-requests",
        json={"scanId": str(scan.id)},
    )
    assert response.status_code == 404, response.text


@pytest.mark.asyncio
async def test_patient_create_review_request_unauthenticated(client, db_session):
    patient = await _make_patient(db_session)
    scan = await _make_scan(db_session, patient)
    await     _make_analysis(db_session, scan)

    await db_session.close()

    response = await client.post(
        "/patient/review-requests",
        json={"scanId": str(scan.id)},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_patient_list_review_requests(client, db_session):
    patient = await _make_patient(db_session)
    scan = await _make_scan(db_session, patient)
    await _make_analysis(db_session, scan)

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)

    await client.post("/patient/review-requests", json={"scanId": str(scan.id)})

    response = await client.get("/patient/review-requests")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["status"] == "pending"


# ---- Doctor review requests ----

@pytest.mark.asyncio
async def test_doctor_accept_and_complete_review_request(client, db_session):
    patient = await _make_patient(db_session)
    doctor = await _make_doctor(db_session)
    scan = await _make_scan(db_session, patient)
    await _make_analysis(db_session, scan)

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)
    create = await client.post(
        "/patient/review-requests",
        json={"scanId": str(scan.id)},
    )
    assert create.status_code == 201
    request_id = create.json()["id"]

    await db_session.close()
    await _login_doctor(client)

    accept = await client.post(f"/doctor/review-requests/{request_id}/accept", json={})
    assert accept.status_code == 200, accept.text
    assert accept.json()["status"] == "in_review"
    assert accept.json()["doctorId"] == str(doctor.id)

    complete = await client.post(
        f"/doctor/review-requests/{request_id}/complete",
        json={
            "findings": "No evidence of pneumonia on this view.",
            "observations": "Correlate clinically with symptoms.",
        },
    )
    assert complete.status_code == 200, complete.text
    data = complete.json()
    assert data["status"] == "completed"
    assert data["findings"] == "No evidence of pneumonia on this view."
    assert data["observations"] == "Correlate clinically with symptoms."
    assert data["reviewedById"] == str(doctor.id)
    assert data["reviewedAt"] is not None


@pytest.mark.asyncio
async def test_doctor_complete_unassigned_review_request(client, db_session):
    patient = await _make_patient(db_session)
    doctor_a = await _make_doctor(db_session, email="dr.a@example.com")
    doctor_b = await _make_doctor(db_session, email="dr.b@example.com")
    scan = await _make_scan(db_session, patient)
    await _make_analysis(db_session, scan)

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)
    create = await client.post(
        "/patient/review-requests", json={"scanId": str(scan.id)}
    )
    request_id = create.json()["id"]

    await db_session.close()
    await _login_doctor(client, email="dr.a@example.com")
    accept = await client.post(f"/doctor/review-requests/{request_id}/accept", json={})
    assert accept.status_code == 200

    await db_session.close()
    await _login_doctor(client, email="dr.b@example.com")
    complete = await client.post(
        f"/doctor/review-requests/{request_id}/complete",
        json={"findings": "No evidence of acute cardiopulmonary disease.", "observations": "Some observations."},
    )
    assert complete.status_code == 403


# ---- Report simplification ----

@pytest.mark.asyncio
async def test_patient_simplify_report_success(client, db_session, fake_llm):
    patient = await _make_patient(db_session)
    scan = await _make_scan(db_session, patient)
    report = await _make_report(db_session, patient, scan)

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)

    response = await client.post(
        "/patient/reports/simplify",
        json={"reportId": str(report.id)},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["reportId"] == str(report.id)
    assert "heart size" in data["simplifiedOverview"].lower()
    assert len(data["termBreakdowns"]) >= 1
    assert "disclaimer" in data
    disclaimer_lower = data["disclaimer"].lower()
    assert "do not establish a diagnosis" in disclaimer_lower or "not a diagnosis" in disclaimer_lower
    assert "healthcare professional" in disclaimer_lower
    assert data["doctorQuestions"]


@pytest.mark.asyncio
async def test_patient_simplify_raw_text(client, db_session, fake_llm):
    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)

    response = await client.post(
        "/patient/reports/simplify",
        json={"reportText": "The lungs are clear. No consolidation is seen."},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["reportId"] is None
    assert "normal" in data["simplifiedOverview"].lower()


@pytest.mark.asyncio
async def test_patient_simplify_report_missing_source(client):
    await _register_patient(client)
    await _login_patient(client)

    response = await client.post(
        "/patient/reports/simplify",
        json={},
    )
    assert response.status_code in (400, 422), response.text


@pytest.mark.asyncio
async def test_patient_simplify_report_unknown_report(client, db_session):
    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)

    response = await client.post(
        "/patient/reports/simplify",
        json={"reportId": str(uuid.uuid4())},
    )
    assert response.status_code == 404


# ---- Scan comparison ----

@pytest.mark.asyncio
async def test_patient_compare_scans_success(client, db_session):
    from app.services.comparison import TORCHXRAYVISION_PATHOLOGY_LABELS

    baseline_scores = {label: 0.1 for label in TORCHXRAYVISION_PATHOLOGY_LABELS}
    followup_scores = {label: 0.1 for label in TORCHXRAYVISION_PATHOLOGY_LABELS}

    patient = await _make_patient(db_session)
    baseline = await _make_scan(db_session, patient, category="Chest X-Ray")
    followup = await _make_scan(db_session, patient, category="Chest X-Ray")
    await _make_analysis(
        db_session,
        baseline,
        predicted="No Finding",
        findings="No acute findings.",
        confidence_values=baseline_scores,
    )
    await _make_analysis(
        db_session,
        followup,
        predicted="No Finding",
        findings="No acute findings.",
        confidence_values=followup_scores,
    )

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)

    response = await client.get(
        f"/patient/scans/compare?baselineId={baseline.id}&followupId={followup.id}"
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["previousScan"]["id"] == str(baseline.id)
    assert data["currentScan"]["id"] == str(followup.id)
    assert data["timeSpanLabel"] is not None
    assert data["comparisonStatus"] == "complete"
    assert len(data["allPathologies"]) == 18
    assert len(data["historicalFindings"]) == 2
    assert "comparable pathologies" in data["comparisonSummary"].lower()


@pytest.mark.asyncio
async def test_patient_compare_scans_same_scan(client, db_session):
    patient = await _make_patient(db_session)
    scan = await _make_scan(db_session, patient)

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_patient(client)

    response = await client.get(
        f"/patient/scans/compare?baselineId={scan.id}&followupId={scan.id}"
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_patient_compare_scans_ownership(client, db_session):
    owner = await _make_patient(db_session, email="c.owner@example.com")
    other = await _make_patient(db_session, email="c.other@example.com")
    scan = await _make_scan(db_session, owner)
    other_scan = await _make_scan(db_session, other)

    await db_session.close()
    await _register_patient(client, {**PATIENT_PAYLOAD, "email": "c.owner@example.com"})
    await db_session.close()
    await _login_patient(client, email="c.owner@example.com")

    response = await client.get(
        f"/patient/scans/compare?baselineId={scan.id}&followupId={other_scan.id}"
    )
    assert response.status_code == 404


# ---- Doctor assessments ----

@pytest.mark.asyncio
async def test_doctor_save_and_get_assessment(client, db_session):
    patient = await _make_patient(db_session)
    doctor = await _make_doctor(db_session)
    scan = await _make_scan(db_session, patient)
    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        scan_title="Scan",
        scan_category="Chest X-Ray",
        submitted_at=datetime.now(timezone.utc),
        status="pending_review",
        priority="normal",
    )
    db_session.add(case)
    await db_session.commit()

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_doctor(client)

    save = await client.put(
        f"/doctor/scans/{scan.id}/assessment",
        json={
            "findings": "Clear lung fields, normal heart size.",
            "observations": "No follow-up required at this time.",
            "notes": "Routine exam.",
        },
    )
    assert save.status_code == 200, save.text
    data = save.json()
    assert data["doctorId"] == str(doctor.id)
    assert data["patientId"] == str(patient.id)
    assert data["scanId"] == str(scan.id)
    assert data["findings"] == "Clear lung fields, normal heart size."

    get = await client.get(f"/doctor/scans/{scan.id}/assessment")
    assert get.status_code == 200
    assert get.json()["findings"] == data["findings"]
    assert get.json()["id"] == data["id"]


@pytest.mark.asyncio
async def test_doctor_assessment_requires_access(client, db_session):
    patient = await _make_patient(db_session)
    doctor_a = await _make_doctor(db_session, email="assess.a@example.com")
    doctor_b = await _make_doctor(db_session, email="assess.b@example.com")
    scan = await _make_scan(db_session, patient)

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_doctor(client, email="assess.a@example.com")

    save = await client.put(
        f"/doctor/scans/{scan.id}/assessment",
        json={"findings": "findings", "observations": "obs"},
    )
    # No appointment/case relationship => not authorized
    assert save.status_code == 403, save.text

    await db_session.close()
    await _login_doctor(client, email="assess.b@example.com")
    get = await client.get(f"/doctor/scans/{scan.id}/assessment")
    assert get.status_code == 403


# ---- Case findings and sign-off ----

@pytest.mark.asyncio
async def test_doctor_update_case_with_findings_and_signoff(client, db_session):
    patient = await _make_patient(db_session)
    doctor = await _make_doctor(db_session)
    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        scan_title="Case Scan",
        scan_category="X-Ray",
        submitted_at=datetime.now(timezone.utc),
        status="pending_review",
        priority="normal",
    )
    db_session.add(case)
    await db_session.commit()

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_doctor(client)

    response = await client.patch(
        f"/doctor/cases/{case.id}",
        json={
            "status": "verified",
            "findings": "Consistent with normal variant.",
            "observations": "No treatment required.",
            "doctorNotes": "Dictated notes.",
            "signaturePinOrPassphrase": "pin-123",
        },
    )
    assert response.status_code == 200, response.text

    detail = await client.get(f"/doctor/cases/{case.id}")
    assert detail.status_code == 200
    data = detail.json()
    assert data["status"] == "verified"
    assert data["doctorFindings"] == "Consistent with normal variant."
    assert data["doctorObservations"] == "No treatment required."
    assert data["doctorNotes"] == "Dictated notes."
    assert data["signedOffById"] == str(doctor.id)
    assert data["signedOffAt"] is not None


@pytest.mark.asyncio
async def test_doctor_case_invalid_transition(client, db_session):
    patient = await _make_patient(db_session)
    doctor = await _make_doctor(db_session)
    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=doctor.id,
        scan_title="Transition",
        scan_category="X-Ray",
        submitted_at=datetime.now(timezone.utc),
        status="verified",
        priority="normal",
    )
    db_session.add(case)
    await db_session.commit()

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_doctor(client)

    response = await client.patch(
        f"/doctor/cases/{case.id}",
        json={"status": "in_review"},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_doctor_case_unauthorized(client, db_session):
    patient = await _make_patient(db_session)
    owner = await _make_doctor(db_session, email="case.owner@example.com")
    intruder = await _make_doctor(db_session, email="case.intruder@example.com")
    case = Case(
        id=uuid.uuid4(),
        patient_id=patient.id,
        doctor_id=owner.id,
        scan_title="Owned",
        scan_category="X-Ray",
        submitted_at=datetime.now(timezone.utc),
        status="pending_review",
        priority="normal",
    )
    db_session.add(case)
    await db_session.commit()

    await db_session.close()
    await _register_patient(client)
    await db_session.close()
    await _login_doctor(client, email="case.intruder@example.com")

    response = await client.patch(
        f"/doctor/cases/{case.id}",
        json={"status": "verified"},
    )
    assert response.status_code == 404
