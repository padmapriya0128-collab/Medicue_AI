import io
from pathlib import Path

import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian
from sqlalchemy import select

from app.core.config import settings
from app.main import app
from app.models.user import Scan, User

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


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    storage_root = tmp_path / "uploads"
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(storage_root))
    return storage_root


def _png_bytes(width=16, height=16, color=(120, 40, 40)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return buffer.getvalue()


def _jpeg_bytes(width=16, height=16) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (40, 120, 40)).save(buffer, format="JPEG")
    return buffer.getvalue()


def _dicom_bytes(width=8, height=8) -> bytes:
    array = np.arange(width * height, dtype=np.int16).reshape(height, width)
    file_meta = FileMetaDataset()
    file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    dataset = FileDataset(
        "scan.dcm", {}, file_meta=file_meta, preamble=b"\0" * 128
    )
    dataset.Rows = width
    dataset.Columns = height
    dataset.BitsAllocated = 16
    dataset.BitsStored = 16
    dataset.HighBit = 15
    dataset.PixelRepresentation = 0
    dataset.SamplesPerPixel = 1
    dataset.PhotometricInterpretation = "MONOCHROME2"
    dataset.PixelData = array.tobytes()
    dataset.is_little_endian = True
    dataset.is_implicit_VR = False
    buffer = io.BytesIO()
    dataset.save_as(buffer)
    return buffer.getvalue()


async def _register_patient(client: AsyncClient, payload=None) -> dict:
    payload = payload or PATIENT_REGISTER
    response = await client.post("/patient/auth/register", json=payload)
    assert response.status_code == 201
    return payload


async def _register_doctor(client: AsyncClient) -> dict:
    response = await client.post("/doctor/auth/register", json=DOCTOR_REGISTER)
    assert response.status_code == 201
    return DOCTOR_REGISTER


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


async def _upload_png(client: AsyncClient, filename="xray.png"):
    return await client.post(
        "/patient/scans/upload",
        files={"file": (filename, _png_bytes(), "image/png")},
        data={"scanCategory": "Chest X-ray"},
    )


@pytest.mark.asyncio
async def test_upload_png_success_and_storage(
    client: AsyncClient, db_session, temp_storage: Path
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])

    response = await _upload_png(client)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "uploaded"
    assert data["processingStatus"] == "processed"
    assert data["resolution"] == "16x16"
    assert data["scanCategory"] == "Chest X-ray"
    assert data["imageUrl"].startswith("/patient/scans/")
    assert "storage_key" not in data
    assert str(temp_storage) not in response.text

    originals = list((temp_storage / "patients" / str(patient_id) / "scans").iterdir())
    processed = list((temp_storage / "patients" / str(patient_id) / "processed").iterdir())
    assert len(originals) == 1
    assert len(processed) == 1
    assert originals[0].read_bytes() == _png_bytes()
    assert processed[0].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    listed = await client.get("/patient/scans")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == data["id"]

    detail = await client.get(f"/patient/scans/{data['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == data["id"]


@pytest.mark.asyncio
async def test_upload_jpeg_success(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.jpg", _jpeg_bytes(), "image/jpeg")},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["processingStatus"] == "processed"
    assert data["resolution"] == "16x16"


@pytest.mark.asyncio
async def test_upload_rejects_unsupported_extension(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("notes.txt", _png_bytes(), "text/plain")},
    )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_extension_content_mismatch(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("image.jpg", _png_bytes(), "image/jpeg")},
    )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_corrupted_image(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("corrupted.png", b"\x89PNG\r\n\x1a\nnot-a-real-image", "image/png")},
    )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_empty_file(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_upload_rejects_oversized_file(
    client: AsyncClient, monkeypatch
):
    await _register_patient(client)
    monkeypatch.setattr(settings, "MAX_XRAY_SIZE_MB", 0)
    response = await _upload_png(client, filename="large.png")
    assert response.status_code == 413


@pytest.mark.asyncio
async def test_upload_rejects_non_dicom_dcm_extension(client: AsyncClient):
    await _register_patient(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("scan.dcm", b"not a dicom file", "application/dicom")},
    )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_corrupted_dicom(client: AsyncClient):
    await _register_patient(client)
    corrupted = b"\0" * 128 + b"DICM" + b"garbage" * 200
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("scan.dcm", corrupted, "application/dicom")},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_upload_dicom_success_and_secure_view(
    client: AsyncClient, db_session, temp_storage: Path
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    dicom = _dicom_bytes()

    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("scan.dcm", dicom, "application/dicom")},
        data={"scanCategory": "XR Chest"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["processingStatus"] == "processed"
    assert data["resolution"] == "8x8"

    processed = list((temp_storage / "patients" / str(patient_id) / "processed").iterdir())
    assert len(processed) == 1
    assert processed[0].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    view = await client.get(f"/patient/scans/{data['id']}/view")
    assert view.status_code == 200
    assert view.headers["content-type"].startswith("image/png")

    download = await client.get(f"/patient/scans/{data['id']}/download")
    assert download.status_code == 200
    assert download.content == dicom
    assert download.headers["content-type"] == "application/dicom"


@pytest.mark.asyncio
async def test_scan_list_and_detail_are_scoped_to_owner(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    uploaded = (await _upload_png(client)).json()

    await _register_patient(
        client,
        payload={
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.patient@example.com",
        },
    )

    assert (await client.get("/patient/scans")).json() == []
    assert (await client.get(f"/patient/scans/{uploaded['id']}")).status_code == 404
    assert (await client.get(f"/patient/scans/{uploaded['id']}/download")).status_code == 404
    assert (await client.get(f"/patient/scans/{uploaded['id']}/view")).status_code == 404

    await _login_patient(client)
    assert len((await client.get("/patient/scans")).json()) == 1


@pytest.mark.asyncio
async def test_doctor_can_access_scan_for_patient_with_case(
    client: AsyncClient, db_session
):
    from datetime import datetime, timezone
    from app.models.user import Case

    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    uploaded = (await _upload_png(client)).json()

    await _register_doctor(client)
    doctor_id = await _user_id(db_session, DOCTOR_REGISTER["email"])

    db_session.add(
        Case(
            patient_id=patient_id,
            doctor_id=doctor_id,
            scan_title="Chest X-ray",
            scan_category="xray",
            submitted_at=datetime.now(timezone.utc),
            status="pending_review",
        )
    )
    await db_session.commit()

    await _login_doctor(client)
    listed = await client.get(f"/doctor/scans?patientId={patient_id}")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == uploaded["id"]

    all_authorized = await client.get("/doctor/scans")
    assert all_authorized.status_code == 200
    assert len(all_authorized.json()) == 1

    detail = await client.get(f"/doctor/scans/{uploaded['id']}")
    assert detail.status_code == 200

    view = await client.get(f"/doctor/scans/{uploaded['id']}/view")
    assert view.status_code == 200
    assert view.headers["content-type"].startswith("image/png")

    download = await client.get(f"/doctor/scans/{uploaded['id']}/download")
    assert download.status_code == 200
    assert len(download.content) > 0


@pytest.mark.asyncio
async def test_doctor_cannot_access_unauthorized_scan(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    uploaded = (await _upload_png(client)).json()

    await _register_doctor(client)
    await _login_doctor(client)

    assert (await client.get(f"/doctor/scans?patientId={patient_id}")).status_code == 403
    assert (await client.get(f"/doctor/scans/{uploaded['id']}")).status_code == 403
    assert (await client.get(f"/doctor/scans/{uploaded['id']}/download")).status_code == 403


@pytest.mark.asyncio
async def test_scan_endpoints_require_authentication_and_patient_role(
    client: AsyncClient,
):
    await _register_patient(client)
    uploaded = (await _upload_png(client)).json()

    anonymous = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    async with anonymous:
        assert (await anonymous.get("/patient/scans")).status_code == 401
        assert (
            await anonymous.get(f"/patient/scans/{uploaded['id']}/download")
        ).status_code == 401

    await _register_doctor(client)
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_upload_filename_path_traversal_is_sanitized(
    client: AsyncClient, db_session, temp_storage: Path
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])

    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("../../../../evil.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 201

    result = await db_session.execute(select(Scan))
    scan = result.scalar_one()
    assert ".." not in scan.storage_key
    assert ".." not in (scan.processed_storage_key or "")
    assert scan.storage_key.startswith(f"patients/{patient_id}/scans/")

    assert not (temp_storage.parent / "evil.png").exists()
    assert not (temp_storage.parent.parent / "evil.png").exists()


@pytest.mark.asyncio
async def test_patient_dashboard_includes_scans(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    uploaded = (await _upload_png(client)).json()

    response = await client.get("/patient/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert len(data["scans"]) == 1
    assert data["scans"][0]["id"] == uploaded["id"]
    assert data["scans"][0]["title"]

@pytest.mark.asyncio
async def test_delete_patient_scan_removes_only_target_and_preserves_related(
    client: AsyncClient, db_session, temp_storage: Path
):
    from datetime import datetime, timezone
    import uuid as uuid_lib
    from app.models.user import (
        AIAnalysis,
        Case,
        DoctorAssessment,
        DoctorReviewRequest,
        GeneratedReport,
        MedicalDocument,
        MedicalReport,
        OcrResult,
    )
    from app.services.storage import get_storage

    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    await _register_doctor(client)
    doctor_id = await _user_id(db_session, DOCTOR_REGISTER["email"])
    await _login_patient(client)

    scan1 = (await _upload_png(client, filename="delete_me.png")).json()
    scan2 = (await _upload_png(client, filename="keep_me.png")).json()
    scan1_uuid = uuid_lib.UUID(scan1["id"])
    scan2_uuid = uuid_lib.UUID(scan2["id"])

    storage = get_storage()

    # Load scan rows to get storage keys
    s1 = (await db_session.execute(select(Scan).where(Scan.id == scan1_uuid))).scalar_one()
    s2 = (await db_session.execute(select(Scan).where(Scan.id == scan2_uuid))).scalar_one()
    s1_orig = storage.path(s1.storage_key)
    s1_proc = storage.path(s1.processed_storage_key)
    s2_orig = storage.path(s2.storage_key)
    assert s1_orig.exists() and s1_proc.exists() and s2_orig.exists()

    # Create local heatmap for scan1 and 18-score AI analysis for both scans
    heatmap1_key = storage.save(_png_bytes(), f"patients/{patient_id}/heatmaps", ".png")
    heatmap1_path = storage.path(heatmap1_key)
    scores_18 = {f"Pathology_{i}": round(0.05 * i, 4) for i in range(1, 19)}

    analysis1 = AIAnalysis(
        scan_id=scan1_uuid,
        patient_id=patient_id,
        model_identifier="chest-model",
        model_version="1.0",
        status="completed",
        predicted_class="Pathology_18",
        confidence=0.9,
        confidence_values=scores_18,
        heatmap_storage_key=heatmap1_key,
    )
    analysis2 = AIAnalysis(
        scan_id=scan2_uuid,
        patient_id=patient_id,
        model_identifier="chest-model",
        model_version="1.0",
        status="completed",
        predicted_class="Pathology_1",
        confidence=0.1,
        confidence_values=scores_18,
    )
    db_session.add_all([analysis1, analysis2])
    await db_session.flush()

    # Dependent review request & doctor assessment on scan1
    review_req = DoctorReviewRequest(
        patient_id=patient_id,
        scan_id=scan1_uuid,
        analysis_id=analysis1.id,
        status="pending",
    )
    assessment = DoctorAssessment(
        doctor_id=doctor_id,
        patient_id=patient_id,
        scan_id=scan1_uuid,
        findings="Initial review findings.",
    )
    db_session.add_all([review_req, assessment])

    # Preserved records referencing scan1 / analysis1
    doc_key = storage.save(b"%PDF-1.4 doc", f"patients/{patient_id}/documents", ".pdf")
    doc = MedicalDocument(
        patient_id=patient_id,
        title="Lab Doc",
        document_type="lab_report",
        original_filename="lab.pdf",
        storage_key=doc_key,
        file_format="pdf",
        mime_type="application/pdf",
        file_size_bytes=12,
    )
    db_session.add(doc)
    await db_session.flush()

    ocr = OcrResult(
        patient_id=patient_id,
        document_id=doc.id,
        scan_id=scan1_uuid,
        status="completed",
        extracted_text="sample",
    )
    pdf_key = storage.save(b"%PDF-1.4 report", f"patients/{patient_id}/reports", ".pdf")
    pdf_path = storage.path(pdf_key)
    gen_report = GeneratedReport(
        patient_id=patient_id,
        report_type="xray_analysis",
        title="Generated Report",
        analysis_id=analysis1.id,
        storage_key=pdf_key,
        file_size_bytes=15,
        generation_status="completed",
    )
    case = Case(
        patient_id=patient_id,
        doctor_id=doctor_id,
        scan_title="Case Title",
        scan_category="chest_xray",
        submitted_at=datetime.now(timezone.utc),
        status="pending_review",
        scan_id=str(scan1_uuid),
    )
    med_report = MedicalReport(
        patient_id=patient_id,
        scan_id=str(scan1_uuid),
        title="Doctor Report",
        source_type="doctor_verified",
        status="verified",
    )
    db_session.add_all([ocr, gen_report, case, med_report])
    await db_session.commit()

    # Delete scan1
    resp = await client.delete(f"/patient/scans/{scan1['id']}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["message"] == "Scan deleted successfully."

    # Repeat delete -> 404
    assert (await client.delete(f"/patient/scans/{scan1['id']}")).status_code == 404

    # Stored files for scan1 removed
    assert not s1_orig.exists()
    assert not s1_proc.exists()
    assert not heatmap1_path.exists()

    # Save IDs before expiring session cache
    gen_report_id = gen_report.id
    ocr_id = ocr.id
    case_id = case.id
    med_report_id = med_report.id

    # Expire session cache to verify real DB state
    db_session.expire_all()

    # Scan1 and its dependent rows removed
    assert (await db_session.execute(select(Scan).where(Scan.id == scan1_uuid))).scalar_one_or_none() is None
    assert (await db_session.execute(select(AIAnalysis).where(AIAnalysis.scan_id == scan1_uuid))).scalar_one_or_none() is None
    assert (await db_session.execute(select(DoctorReviewRequest).where(DoctorReviewRequest.scan_id == scan1_uuid))).scalar_one_or_none() is None
    assert (await db_session.execute(select(DoctorAssessment).where(DoctorAssessment.scan_id == scan1_uuid))).scalar_one_or_none() is None

    # GeneratedReport preserved with analysis_id unlinked and PDF still on disk
    gr_after = (await db_session.execute(select(GeneratedReport).where(GeneratedReport.id == gen_report_id))).scalar_one_or_none()
    assert gr_after is not None
    assert gr_after.analysis_id is None
    assert pdf_path.exists()

    # OcrResult, Case, and MedicalReport preserved
    ocr_after = (await db_session.execute(select(OcrResult).where(OcrResult.id == ocr_id))).scalar_one_or_none()
    assert ocr_after is not None
    assert ocr_after.scan_id is None
    assert (await db_session.execute(select(Case).where(Case.id == case_id))).scalar_one_or_none() is not None
    assert (await db_session.execute(select(MedicalReport).where(MedicalReport.id == med_report_id))).scalar_one_or_none() is not None

    # Scan2, its image, and its 18-score AI analysis continue to work
    listed = (await client.get("/patient/scans")).json()
    assert [s["id"] for s in listed] == [scan2["id"]]
    assert (await client.get(f"/patient/scans/{scan2['id']}/view")).status_code == 200
    assert (await client.get(f"/patient/scans/{scan2['id']}/download")).status_code == 200
    assert s2_orig.exists()
    a2_after = (await db_session.execute(select(AIAnalysis).where(AIAnalysis.scan_id == scan2_uuid))).scalar_one_or_none()
    assert a2_after is not None
    assert a2_after.confidence_values == scores_18
    dashboard = (await client.get("/patient/dashboard")).json()
    assert [s["id"] for s in dashboard["scans"]] == [scan2["id"]]


@pytest.mark.asyncio
async def test_delete_patient_scan_allows_external_heatmap_url(
    client: AsyncClient, db_session
):
    import uuid as uuid_lib
    from app.models.user import AIAnalysis

    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    uploaded = (await _upload_png(client)).json()
    scan_uuid = uuid_lib.UUID(uploaded["id"])

    db_session.add(
        AIAnalysis(
            scan_id=scan_uuid,
            patient_id=patient_id,
            status="completed",
            heatmap_storage_key="https://example.com/heatmap.png",
        )
    )
    await db_session.commit()

    resp = await client.delete(f"/patient/scans/{uploaded['id']}")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_delete_patient_scan_enforces_ownership_and_auth(client: AsyncClient):
    await _register_patient(client)
    uploaded = (await _upload_png(client)).json()

    # Unauthenticated -> 401
    anonymous = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    async with anonymous:
        assert (
            await anonymous.delete(f"/patient/scans/{uploaded['id']}")
        ).status_code == 401

    # Another patient -> 404 and scan remains intact
    await _register_patient(
        client,
        payload={
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.scan.delete@example.com",
        },
    )
    assert (
        await client.delete(f"/patient/scans/{uploaded['id']}")
    ).status_code == 404

    # Doctor role -> 403
    await _register_doctor(client)
    await _login_doctor(client)
    assert (
        await client.delete(f"/patient/scans/{uploaded['id']}")
    ).status_code == 403

    # Owner still sees the scan and can delete it -> 200
    await _login_patient(client)
    assert len((await client.get("/patient/scans")).json()) == 1
    assert (
        await client.delete(f"/patient/scans/{uploaded['id']}")
    ).status_code == 200
    assert (await client.get("/patient/scans")).json() == []


@pytest.mark.asyncio
async def test_upload_commit_failure_rolls_back_and_cleans_storage(
    monkeypatch, temp_storage
):
    """When db.commit() fails, rollback occurs and both uploaded files are deleted."""
    from types import SimpleNamespace
    from uuid import UUID
    from fastapi import UploadFile
    from app.api.v1 import scans as scans_api

    saved_keys: list[str] = []
    deleted_keys: list[str] = []
    rolled_back = False

    class FakeStorage:
        def save(self, data: bytes, subdirectory: str, extension: str) -> str:
            key = f"{subdirectory}/obj_{len(saved_keys)}{extension}"
            saved_keys.append(key)
            return key

        def delete(self, key: str) -> None:
            deleted_keys.append(key)

    class FailingCommitDB:
        def add(self, obj):
            pass

        async def commit(self):
            raise RuntimeError("simulated commit failure")

        async def rollback(self):
            nonlocal rolled_back
            rolled_back = True

        async def refresh(self, obj):
            raise AssertionError("refresh must not run after commit failure")

    monkeypatch.setattr(scans_api, "get_storage", lambda: FakeStorage())
    fake_user = SimpleNamespace(id=UUID("00000000-0000-0000-0000-000000000001"))
    upload = UploadFile(file=io.BytesIO(_png_bytes()), filename="test.png")

    with pytest.raises(RuntimeError, match="simulated commit failure"):
        await scans_api.upload_scan(
            file=upload,
            scanCategory="chest-xray",
            current_user=fake_user,
            db=FailingCommitDB(),
        )

    assert rolled_back is True
    assert len(saved_keys) == 2
    assert set(deleted_keys) == set(saved_keys)


@pytest.mark.asyncio
async def test_upload_refresh_failure_preserves_committed_storage_objects(
    monkeypatch, temp_storage
):
    """When db.commit() succeeds but db.refresh() fails, storage objects must NOT be deleted."""
    from types import SimpleNamespace
    from uuid import UUID
    from fastapi import UploadFile
    from app.api.v1 import scans as scans_api

    saved_keys: list[str] = []
    deleted_keys: list[str] = []
    rolled_back = False
    committed = False

    class FakeStorage:
        def save(self, data: bytes, subdirectory: str, extension: str) -> str:
            key = f"{subdirectory}/obj_{len(saved_keys)}{extension}"
            saved_keys.append(key)
            return key

        def delete(self, key: str) -> None:
            deleted_keys.append(key)

    class FailingRefreshDB:
        def add(self, obj):
            pass

        async def commit(self):
            nonlocal committed
            committed = True

        async def rollback(self):
            nonlocal rolled_back
            rolled_back = True

        async def refresh(self, obj):
            raise RuntimeError("simulated refresh failure")

    monkeypatch.setattr(scans_api, "get_storage", lambda: FakeStorage())
    fake_user = SimpleNamespace(id=UUID("00000000-0000-0000-0000-000000000002"))
    upload = UploadFile(file=io.BytesIO(_png_bytes()), filename="test.png")

    with pytest.raises(RuntimeError, match="simulated refresh failure"):
        await scans_api.upload_scan(
            file=upload,
            scanCategory="chest-xray",
            current_user=fake_user,
            db=FailingRefreshDB(),
        )

    assert committed is True
    assert rolled_back is False
    assert len(saved_keys) == 2
    assert deleted_keys == []