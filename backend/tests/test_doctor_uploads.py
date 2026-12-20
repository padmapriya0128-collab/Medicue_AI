import io
import uuid
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from PIL import Image
from pydicom import dcmwrite
from pydicom.dataset import FileDataset, FileMetaDataset

from app.core.security import hash_password
from app.main import app
from app.models.user import (
    Appointment,
    Case,
    Scan,
    User,
)


PATIENT_REGISTER = {
    "fullName": "Upload Patient",
    "email": "upload.patient@example.com",
    "phone": "+1234567890",
    "password": "Password123",
    "confirmPassword": "Password123",
}

DOCTOR_REGISTER = {
    "fullName": "Dr. Upload Doctor",
    "email": "upload.doctor@example.com",
    "specialty": "Radiology",
    "registrationNumber": "REG-UPLOAD-001",
    "password": "SecurePass123",
}


async def _login_patient(client: AsyncClient, email: str, password: str = "Password123"):
    response = await client.post("/patient/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text


async def _login_doctor(client: AsyncClient, email: str, password: str = "SecurePass123"):
    response = await client.post("/doctor/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text


def _make_user(db_session, email: str, role: str, full_name: str, password: str) -> User:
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


def _make_patient_with_appointment(db_session, doctor: User, patient: User):
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=doctor.id,
        patient_id=patient.id,
        appointment_date=datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc),
        time_slot="10:00",
        consultation_type="in_person",
        reason_for_visit="X-ray review",
        status="confirmed",
    )
    db_session.add(appt)
    return appt


def _png_bytes(width=64, height=64) -> bytes:
    buf = io.BytesIO()
    Image.new("L", (width, height), color=128).save(buf, format="PNG")
    return buf.getvalue()


def _valid_dicom_bytes() -> bytes:
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid

    buffer = io.BytesIO()
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.2"  # CT Image Storage
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.ImplementationClassUID = "1.2.3.4"
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = FileDataset("test.dcm", {}, file_meta=meta, preamble=b"\0" * 128)
    ds.PatientName = "Test"
    ds.Rows = 8
    ds.Columns = 8
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PixelData = b"\x80" * (8 * 8)
    dcmwrite(buffer, ds, enforce_file_format=True)
    return buffer.getvalue()


# ---------------- Authentication ----------------


@pytest.mark.asyncio
async def test_doctor_upload_requires_authentication(client):
    response = await client.post(
        "/doctor/scans/upload",
        files={"file": ("x.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_doctor_upload_forbids_patient_role(client, db_session):
    patient = _make_user(
        db_session, "upatient@example.com", "patient", "Up Patient", "Password123"
    )
    await db_session.flush()
    await db_session.commit()

    await _login_patient(client, "upatient@example.com")
    response = await client.post(
        "/doctor/scans/upload",
        files={"file": ("x.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 403


# ---------------- Option A: upload for authorized patient ----------------


@pytest.mark.asyncio
async def test_doctor_upload_for_authorized_patient(client, db_session):
    doctor = _make_user(db_session, "ud@example.com", "doctor", "Dr. U", "SecurePass123")
    patient = _make_user(db_session, "up2@example.com", "patient", "Up Patient 2", "Password123")
    _make_patient_with_appointment(db_session, doctor, patient)
    await db_session.flush()
    await db_session.commit()

    await _login_doctor(client, "ud@example.com")
    await db_session.close()

    response = await client.post(
        "/doctor/scans/upload",
        files={"file": ("chest.png", _png_bytes(), "image/png")},
        data={"scanCategory": "Chest X-ray", "patientId": str(patient.id)},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["isIndependent"] is False
    assert data["uploadedById"] == str(doctor.id)
    # The patient should be able to see it in their scan list.
    await _login_patient(client, "up2@example.com")
    patient_scans = (await client.get("/patient/scans")).json()
    assert any(s["id"] == data["id"] for s in patient_scans)


@pytest.mark.asyncio
async def test_doctor_upload_blocks_unauthorized_patient(client, db_session):
    doctor = _make_user(db_session, "ud2@example.com", "doctor", "Dr. U2", "SecurePass123")
    other_patient = _make_user(db_session, "otherp@example.com", "patient", "Other P", "Password123")
    await db_session.flush()
    await db_session.commit()

    await _login_doctor(client, "ud2@example.com")
    await db_session.close()

    response = await client.post(
        "/doctor/scans/upload",
        files={"file": ("chest.png", _png_bytes(), "image/png")},
        data={"patientId": str(other_patient.id)},
    )
    assert response.status_code == 403, response.text


# ---------------- Option B: independent doctor upload ----------------


@pytest.mark.asyncio
async def test_doctor_independent_upload_is_private(client, db_session):
    doctor_a = _make_user(db_session, "ida@example.com", "doctor", "Dr. IA", "SecurePass123")
    doctor_b = _make_user(db_session, "idb@example.com", "doctor", "Dr. IB", "SecurePass123")
    patient = _make_user(db_session, "ip@example.com", "patient", "IP", "Password123")
    await db_session.flush()
    await db_session.commit()

    await _login_doctor(client, "ida@example.com")
    created = await client.post(
        "/doctor/scans/upload",
        files={"file": ("independent.png", _png_bytes(), "image/png")},
        data={"scanCategory": "Other Diagnostic X-ray"},
    )
    assert created.status_code == 201, created.text
    scan_id = created.json()["id"]
    assert created.json()["isIndependent"] is True
    assert created.json()["uploadedById"] == str(doctor_a.id)
    await db_session.close()

    # Patient cannot see it in their own scan list.
    await _login_patient(client, "ip@example.com")
    patient_scans = (await client.get("/patient/scans")).json()
    assert all(s["id"] != scan_id for s in patient_scans)

    # Other doctor cannot access/view it.
    await _login_doctor(client, "idb@example.com")
    assert (await client.get(f"/doctor/scans/{scan_id}")).status_code == 403
    assert (await client.get(f"/doctor/scans/{scan_id}/view")).status_code == 403

    # Owner can view and it appears in their independent uploads list.
    await _login_doctor(client, "ida@example.com")
    assert (await client.get(f"/doctor/scans/{scan_id}")).status_code == 200
    assert (await client.get(f"/doctor/scans/{scan_id}/view")).status_code == 200
    mine = (await client.get("/doctor/my-scans")).json()
    assert any(s["id"] == scan_id for s in mine)
    assert all(s["isIndependent"] for s in mine)


@pytest.mark.asyncio
async def test_doctor_independent_upload_not_in_doctor_patient_list(client, db_session):
    doctor = _make_user(db_session, "il@example.com", "doctor", "Dr. IL", "SecurePass123")
    patient = _make_user(db_session, "ilp@example.com", "patient", "ILP", "Password123")
    _make_patient_with_appointment(db_session, doctor, patient)
    await db_session.flush()
    await db_session.commit()

    await _login_doctor(client, "il@example.com")
    await client.post(
        "/doctor/scans/upload",
        files={"file": ("indep.png", _png_bytes(), "image/png")},
    )
    # Independent upload should NOT appear when listing a specific authorized patient's scans.
    await db_session.close()
    patient_scans = (await client.get(f"/doctor/scans?patientId={patient.id}")).json()
    # The independent upload has no patient, so it must not be in this patient's list.
    assert all("indep" not in s["title"].lower() for s in patient_scans)


# ---------------- Listing / view / download ----------------


@pytest.mark.asyncio
async def test_doctor_lists_only_own_independent_uploads(client, db_session):
    doctor_a = _make_user(db_session, "la@example.com", "doctor", "Dr. LA", "SecurePass123")
    doctor_b = _make_user(db_session, "lb@example.com", "doctor", "Dr. LB", "SecurePass123")
    await db_session.flush()
    await db_session.commit()

    await _login_doctor(client, "la@example.com")
    a1 = (await client.post(
        "/doctor/scans/upload",
        files={"file": ("a1.png", _png_bytes(), "image/png")},
    )).json()["id"]
    await db_session.close()

    await _login_doctor(client, "lb@example.com")
    b1 = (await client.post(
        "/doctor/scans/upload",
        files={"file": ("b1.png", _png_bytes(), "image/png")},
    )).json()["id"]
    await db_session.close()

    await _login_doctor(client, "la@example.com")
    mine = (await client.get("/doctor/my-scans")).json()
    ids = [s["id"] for s in mine]
    assert a1 in ids
    assert b1 not in ids


# ---------------- Invalid files ----------------


@pytest.mark.asyncio
async def test_doctor_upload_patients_lists_authorized_only(client, db_session):
    doctor = _make_user(db_session, "dp@example.com", "doctor", "Dr. DP", "SecurePass123")
    authorized = _make_user(db_session, "apa@example.com", "patient", "Auth P", "Password123")
    unauthorized = _make_user(db_session, "upa@example.com", "patient", "Unauth P", "Password123")
    _make_patient_with_appointment(db_session, doctor, authorized)
    # no appointment/case for unauthorized patient
    await db_session.flush()
    await db_session.commit()

    await _login_doctor(client, "dp@example.com")
    await db_session.close()

    response = await client.get("/doctor/upload-patients")
    assert response.status_code == 200, response.text
    ids = {p["id"] for p in response.json()}
    assert str(authorized.id) in ids
    assert str(unauthorized.id) not in ids


@pytest.mark.asyncio
async def test_doctor_upload_endpoints_forbid_patient_role(client, db_session):
    patient = _make_user(db_session, "pd@example.com", "patient", "PD", "Password123")
    await db_session.flush()
    await db_session.commit()

    await _login_patient(client, "pd@example.com")
    assert (await client.get("/doctor/my-scans")).status_code == 403
    assert (await client.get("/doctor/upload-patients")).status_code == 403
    assert (await client.get("/doctor/scans/00000000-0000-0000-0000-000000000000")).status_code == 403


@pytest.mark.asyncio
async def test_invalid_files_rejected_by_doctor_upload(client, db_session):
    doctor = _make_user(db_session, "inv2@example.com", "doctor", "Dr. Inv2", "SecurePass123")
    await db_session.flush()
    await db_session.commit()

    await _login_doctor(client, "inv2@example.com")
    # Wrong extension / content type
    r1 = await client.post(
        "/doctor/scans/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert r1.status_code == 415
    # Corrupt image
    r2 = await client.post(
        "/doctor/scans/upload",
        files={"file": ("broken.png", b"not a png", "image/png")},
    )
    assert r2.status_code == 415


@pytest.mark.asyncio
async def test_doctor_upload_accepts_valid_dicom(client, db_session):
    doctor = _make_user(db_session, "dicom@example.com", "doctor", "Dr. DICOM", "SecurePass123")
    await db_session.flush()
    await db_session.commit()

    await _login_doctor(client, "dicom@example.com")
    response = await client.post(
        "/doctor/scans/upload",
        files={"file": ("study.dcm", _valid_dicom_bytes(), "application/dicom")},
        data={"scanCategory": "Chest X-ray"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["isIndependent"] is True


@pytest.mark.asyncio
# ---------------- Existing patient upload regression ----------------


@pytest.mark.asyncio
async def test_patient_upload_still_works(client, db_session):
    patient = _make_user(db_session, "pu@example.com", "patient", "PU", "Password123")
    await db_session.flush()
    await db_session.commit()

    await _login_patient(client, "pu@example.com")
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("chest.png", _png_bytes(), "image/png")},
        data={"scanCategory": "Chest X-ray"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["isIndependent"] is False
    assert data["uploadedById"] == str(patient.id)
    patient_scans = (await client.get("/patient/scans")).json()
    assert any(s["id"] == data["id"] for s in patient_scans)


@pytest.mark.asyncio
async def test_patient_cannot_list_doctor_independent_scans(client, db_session):
    doctor = _make_user(db_session, "np@example.com", "doctor", "Dr. NP", "SecurePass123")
    patient = _make_user(db_session, "npp@example.com", "patient", "NPP", "Password123")
    _make_patient_with_appointment(db_session, doctor, patient)
    await db_session.flush()
    await db_session.commit()

    await _login_doctor(client, "np@example.com")
    await client.post("/doctor/scans/upload", files={"file": ("indep2.png", _png_bytes(), "image/png")})
    await db_session.close()

    await _login_patient(client, "npp@example.com")
    patient_scans = (await client.get("/patient/scans")).json()
    assert all(s["isIndependent"] is False for s in patient_scans)
