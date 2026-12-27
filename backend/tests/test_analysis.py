import io
import json
import logging
from datetime import datetime, timezone
from uuid import UUID

import httpx
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian
from sqlalchemy import select

from app.ai.errors import GradCAMNotAvailableError, ModelUnavailableError
from app.ai.gradcam import generate_gradcam
from app.ai.model import (
    REGION_MODEL_CONFIGS,
    RegionModelConfig,
    get_model_registry,
    reset_model_registry,
)
from app.ai.preprocessing import prepare_scan_array
from app.core.config import settings
from app.main import app
from app.models.user import AIAnalysis, Scan, User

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
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "AI_MODEL_PATH", "")
    monkeypatch.setattr(settings, "AI_CLASS_LABELS", "")
    reset_model_registry()
    return tmp_path / "uploads"


def _png_bytes(width=16, height=16) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (90, 90, 90)).save(buffer, format="PNG")
    return buffer.getvalue()


def _dicom_bytes(width=8, height=8) -> bytes:
    array = np.arange(width * height, dtype=np.int16).reshape(height, width)
    file_meta = FileMetaDataset()
    file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    dataset = FileDataset("scan.dcm", {}, file_meta=file_meta, preamble=b"\0" * 128)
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


async def _register_patient(client: AsyncClient, payload=None) -> None:
    response = await client.post(
        "/patient/auth/register", json=payload or PATIENT_REGISTER
    )
    assert response.status_code == 201


async def _register_doctor(client: AsyncClient) -> None:
    response = await client.post("/doctor/auth/register", json=DOCTOR_REGISTER)
    assert response.status_code == 201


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


async def _upload_png(client: AsyncClient) -> dict:
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.png", _png_bytes(), "image/png")},
        data={"scanCategory": "Chest X-ray"},
    )
    assert response.status_code == 201
    return response.json()


async def _user_id(db_session, email: str):
    result = await db_session.execute(select(User).where(User.email == email))
    return result.scalar_one().id


async def _scan_by_id(db_session, scan_id: str) -> Scan:
    result = await db_session.execute(select(Scan).where(Scan.id == UUID(scan_id)))
    return result.scalar_one()


@pytest.mark.asyncio
async def test_analysis_without_weights_is_unavailable_and_non_fabricated(
    client: AsyncClient, db_session, monkeypatch
):
    from app.ai.hosted_model import reset_hosted_adapter
    from app.core.config import settings as app_settings

    monkeypatch.setattr(app_settings, "HOSTED_CHEST_MODEL_ENABLED", False)
    monkeypatch.setattr(app_settings, "HOSTED_CHEST_MODEL_URL", "")
    monkeypatch.setattr(app_settings, "HOSTED_CHEST_MODEL_API_KEY", "")
    await reset_hosted_adapter()

    await _register_patient(client)
    scan = await _upload_png(client)

    response = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "model_unavailable"
    assert data["predictedClass"] is None
    assert data["confidence"] is None
    assert data["confidenceValues"] is None
    assert data["findings"] is None
    assert data["heatmapUrl"] is None
    assert data["gradCamAvailable"] is False
    assert "weights" in data["errorMessage"].lower()
    assert "not a diagnosis" in data["disclaimer"].lower()

    result = await db_session.execute(
        select(AIAnalysis).where(AIAnalysis.scan_id == UUID(scan["id"]))
    )
    assert result.scalar_one() is not None


@pytest.mark.asyncio
async def test_analysis_retry_does_not_create_duplicates(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    scan = await _upload_png(client)

    first = (await client.post(f"/patient/scans/{scan['id']}/analysis")).json()
    second = (await client.post(f"/patient/scans/{scan['id']}/analysis")).json()
    assert first["id"] == second["id"]

    result = await db_session.execute(
        select(AIAnalysis).where(AIAnalysis.scan_id == UUID(scan["id"]))
    )
    assert len(result.scalars().all()) == 1


@pytest.mark.asyncio
async def test_get_analysis_and_list_are_scoped_to_patient(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    scan = await _upload_png(client)

    created = (await client.post(f"/patient/scans/{scan['id']}/analysis")).json()
    detail = await client.get(f"/patient/scans/{scan['id']}/analysis")
    assert detail.status_code == 200
    assert detail.json()["id"] == created["id"]

    listed = await client.get("/patient/ai-analyses")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == created["id"]

    await _register_patient(
        client,
        payload={
            **PATIENT_REGISTER,
            "fullName": "Bob Patient",
            "email": "bob.patient@example.com",
        },
    )
    assert (await client.get(f"/patient/scans/{scan['id']}/analysis")).status_code == 404
    assert (await client.get("/patient/ai-analyses")).json() == []


@pytest.mark.asyncio
async def test_doctor_can_retrieve_authorized_analysis(
    client: AsyncClient, db_session
):
    from app.models.user import Case

    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    scan = await _upload_png(client)
    analysis = (await client.post(f"/patient/scans/{scan['id']}/analysis")).json()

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
    response = await client.get(f"/doctor/scans/{scan['id']}/analysis")
    assert response.status_code == 200
    assert response.json()["id"] == analysis["id"]

    listed = await client.get(f"/doctor/ai-analyses?patientId={patient_id}")
    assert listed.status_code == 200
    assert len(listed.json()) == 1


@pytest.mark.asyncio
async def test_doctor_cannot_access_unauthorized_analysis(
    client: AsyncClient, db_session
):
    await _register_patient(client)
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
    scan = await _upload_png(client)
    await client.post(f"/patient/scans/{scan['id']}/analysis")

    await _register_doctor(client)
    await _login_doctor(client)

    assert (
        await client.get(f"/doctor/scans/{scan['id']}/analysis")
    ).status_code == 403
    assert (
        await client.get(f"/doctor/ai-analyses?patientId={patient_id}")
    ).status_code == 403


@pytest.mark.asyncio
async def test_heatmap_unavailable_returns_404(client: AsyncClient, db_session):
    from app.models.user import Case

    await _register_patient(client)
    scan = await _upload_png(client)
    await client.post(f"/patient/scans/{scan['id']}/analysis")

    assert (
        await client.get(f"/patient/scans/{scan['id']}/analysis/heatmap")
    ).status_code == 404

    await _register_doctor(client)
    doctor_id = await _user_id(db_session, DOCTOR_REGISTER["email"])
    patient_id = await _user_id(db_session, PATIENT_REGISTER["email"])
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
    assert (
        await client.get(f"/doctor/scans/{scan['id']}/analysis/heatmap")
    ).status_code == 404


@pytest.mark.asyncio
async def test_analysis_requires_patient_role_and_auth(
    client: AsyncClient,
):
    await _register_patient(client)
    scan = await _upload_png(client)

    await _register_doctor(client)
    assert (
        await client.post(f"/patient/scans/{scan['id']}/analysis")
    ).status_code == 403

    anonymous = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    async with anonymous:
        assert (
            await anonymous.get(f"/patient/scans/{scan['id']}/analysis")
        ).status_code == 401


@pytest.mark.asyncio
async def test_analysis_missing_scan_returns_404(client: AsyncClient):
    await _register_patient(client)
    response = await client.get(
        "/patient/scans/00000000-0000-0000-0000-000000000000/analysis"
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_preprocessing_supports_png_and_dicom(
    client: AsyncClient, db_session
):
    await _register_patient(client)

    png_scan = await _upload_png(client)
    png = await _scan_by_id(db_session, png_scan["id"])
    array = prepare_scan_array(png, 32)
    assert array.shape == (32, 32, 1)
    assert array.dtype == np.float32
    assert float(array.min()) >= 0.0
    assert float(array.max()) <= 1.0

    dicom_response = await client.post(
        "/patient/scans/upload",
        files={"file": ("scan.dcm", _dicom_bytes(), "application/dicom")},
    )
    assert dicom_response.status_code == 201
    dicom = await _scan_by_id(db_session, dicom_response.json()["id"])
    dicom_array = prepare_scan_array(dicom, 32)
    assert dicom_array.shape == (32, 32, 1)
    assert float(dicom_array.min()) >= 0.0
    assert float(dicom_array.max()) <= 1.0


@pytest.mark.asyncio
async def test_model_loader_reports_missing_weights(monkeypatch):
    reset_model_registry()
    monkeypatch.setattr(settings, "AI_MODEL_PATH", "")
    monkeypatch.setattr(settings, "AI_CLASS_LABELS", "")
    with pytest.raises(ModelUnavailableError, match="weights"):
        get_model_registry().load("chest")


@pytest.mark.asyncio
async def test_gradcam_limitation_is_reported(db_session):
    with pytest.raises(GradCAMNotAvailableError):
        generate_gradcam(None, None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Multi-region model registry tests
# ---------------------------------------------------------------------------


def test_registry_registers_all_regions():
    reset_model_registry()
    registry = get_model_registry()
    regions = registry.list_regions()
    expected = ["chest", "elbow", "hand", "knee", "other", "shoulder", "spine", "wrist"]
    assert sorted(regions) == expected


def test_registry_has_model_for_registered_region():
    reset_model_registry()
    registry = get_model_registry()
    assert registry.has_model("chest") is True
    assert registry.has_model("hand") is True
    assert registry.has_model("wrist") is True
    assert registry.has_model("unknown-region") is False


def test_registry_returns_config_for_region():
    reset_model_registry()
    registry = get_model_registry()
    config = registry.get_config("chest")
    assert config is not None
    assert config.region == "chest"
    assert config.model_id == "chest-xray-v1"
    assert config.task == "classification"
    assert config.gradcam_supported is False


def test_registry_returns_none_for_unknown_region():
    reset_model_registry()
    registry = get_model_registry()
    assert registry.get_config("nonexistent") is None


def test_registry_lazy_loading_no_models_loaded_upfront():
    reset_model_registry()
    registry = get_model_registry()
    # No models should be loaded before any call to load()
    assert len(registry._models) == 0
    assert len(registry._errors) == 0


@pytest.mark.asyncio
async def test_region_model_load_reports_missing_weights(monkeypatch):
    reset_model_registry()
    registry = get_model_registry()
    monkeypatch.setattr(settings, "AI_CLASS_LABELS", "Normal,Pneumonia")
    with pytest.raises(ModelUnavailableError, match="weights"):
        registry.load("chest")
    # Error should be cached per region, not affect other regions
    assert registry._errors.get("chest") is not None
    assert registry._errors.get("hand") is None


@pytest.mark.asyncio
async def test_region_cross_isolation_chest_not_used_for_hand():
    reset_model_registry()
    registry = get_model_registry()
    chest_config = registry.get_config("chest")
    hand_config = registry.get_config("hand")
    assert chest_config is not None
    assert hand_config is not None
    assert chest_config.model_id != hand_config.model_id
    assert chest_config.region != hand_config.region


@pytest.mark.asyncio
async def test_scan_category_to_region_mapping():
    from app.ai.model import SCAN_CATEGORY_TO_REGION

    assert SCAN_CATEGORY_TO_REGION["chest-xray"] == "chest"
    assert SCAN_CATEGORY_TO_REGION["hand x-ray"] == "hand"
    assert SCAN_CATEGORY_TO_REGION["wrist xray"] == "wrist"
    assert SCAN_CATEGORY_TO_REGION["shoulder-xray"] == "shoulder"
    assert SCAN_CATEGORY_TO_REGION["elbow x-ray"] == "elbow"
    assert SCAN_CATEGORY_TO_REGION["knee-xray"] == "knee"
    assert SCAN_CATEGORY_TO_REGION["spine xray"] == "spine"
    assert SCAN_CATEGORY_TO_REGION["other-xray"] == "other"
    # Unknown categories should not be mapped
    assert "mri brain" not in SCAN_CATEGORY_TO_REGION
    assert "ct scan" not in SCAN_CATEGORY_TO_REGION


@pytest.mark.asyncio
async def test_analysis_with_unknown_category_returns_model_unavailable(
    client: AsyncClient, db_session
):
    """Scan category that doesn't map to any region → model_unavailable."""
    await _register_patient(client)

    # Upload with an unrecognized scan category
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.png", _png_bytes(), "image/png")},
        data={"scanCategory": "MRI Brain"},
    )
    assert response.status_code == 201
    scan = response.json()

    analysis = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert analysis.status_code == 200
    data = analysis.json()
    assert data["status"] == "model_unavailable"
    assert "region" in data["errorMessage"].lower()
    assert data["predictedClass"] is None
    assert data["confidence"] is None
    assert data["findings"] is None


@pytest.mark.asyncio
async def test_analysis_with_missing_category_returns_model_unavailable(
    client: AsyncClient, db_session
):
    """Scan with no scan_category → model_unavailable."""
    await _register_patient(client)

    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.png", _png_bytes(), "image/png")},
        data={},
    )
    assert response.status_code == 201
    scan = response.json()

    analysis = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert analysis.status_code == 200
    data = analysis.json()
    assert data["status"] == "model_unavailable"
    assert "region" in data["errorMessage"].lower()


@pytest.mark.asyncio
async def test_analysis_with_known_category_still_model_unavailable_without_weights(
    client: AsyncClient, db_session
):
    """Known category (chest) → model_unavailable because no weights configured."""
    await _register_patient(client)

    scan = await _upload_png(client)  # category "Chest X-ray" → chest region

    analysis = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert analysis.status_code == 200
    data = analysis.json()
    assert data["status"] == "model_unavailable"
    assert "weights" in data["errorMessage"].lower()
    assert "chest" in data["errorMessage"].lower()
    assert data["predictedClass"] is None
    assert data["confidence"] is None
    assert data["confidenceValues"] is None
    assert data["findings"] is None
    assert data["heatmapUrl"] is None
    assert data["gradCamAvailable"] is False
    assert "not a diagnosis" in data["disclaimer"].lower()


@pytest.mark.asyncio
async def test_analysis_endpoint_still_compatible_after_region_change(
    client: AsyncClient, db_session
):
    """Existing analysis flow still works with region-based selection."""
    await _register_patient(client)
    scan = await _upload_png(client)

    created = (await client.post(f"/patient/scans/{scan['id']}/analysis")).json()
    detail = await client.get(f"/patient/scans/{scan['id']}/analysis")
    assert detail.status_code == 200
    assert detail.json()["id"] == created["id"]

    listed = await client.get("/patient/ai-analyses")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == created["id"]


# ---------------------------------------------------------------------------
# Body-region identification focused tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_identification_all_supported_category_mappings():
    """Every registered category maps unambiguously to a region."""
    from app.ai.identification import identify_region_from_category

    mappings = {
        "Chest X-ray": "chest",
        "chest xray": "chest",
        "CHEST-XRAY": "chest",
        "Hand X-ray": "hand",
        "hand xray": "hand",
        "Wrist X-ray": "wrist",
        "wrist xray": "wrist",
        "Shoulder X-ray": "shoulder",
        "shoulder xray": "shoulder",
        "Elbow X-ray": "elbow",
        "elbow xray": "elbow",
        "Knee X-ray": "knee",
        "knee xray": "knee",
        "Spine X-ray": "spine",
        "spine xray": "spine",
        "Other X-ray": "other",
        "other xray": "other",
    }
    for category, expected_region in mappings.items():
        result = identify_region_from_category(category)
        assert result.status == "provided_category", category
        assert result.source == "provided_category", category
        assert result.region == expected_region, category
        assert result.message is not None


@pytest.mark.asyncio
async def test_identification_unknown_category():
    """Unknown category returns unidentified, never guesses."""
    from app.ai.identification import identify_region_from_category

    result = identify_region_from_category("MRI Brain")
    assert result.status == "unidentified"
    assert result.region is None
    assert result.source is None
    assert result.message is not None


@pytest.mark.asyncio
async def test_identification_missing_category():
    """Missing category returns unidentified."""
    from app.ai.identification import identify_region_from_category

    result = identify_region_from_category(None)
    assert result.status == "unidentified"
    assert result.region is None
    assert result.source is None

    result = identify_region_from_category("")
    assert result.status == "unidentified"
    assert result.region is None

    result = identify_region_from_category("   ")
    assert result.status == "unidentified"
    assert result.region is None


@pytest.mark.asyncio
async def test_identification_classifier_unavailable_without_weights():
    """Automatic identification returns classifier_unavailable, never fabricates."""
    from app.ai.identification import identify_region_automatically

    result = identify_region_automatically(b"fake-image-bytes")
    assert result.status == "classifier_unavailable"
    assert result.region is None
    assert result.source is None
    assert "classifier" in result.message.lower()
    assert "weights" in result.message.lower()


@pytest.mark.asyncio
async def test_identification_no_fabricated_confidence():
    """Identification never returns confidence scores."""
    from app.ai.identification import identify_region_from_category

    result = identify_region_from_category("Chest X-ray")
    assert not hasattr(result, "confidence")
    assert result.status == "provided_category"


@pytest.mark.asyncio
async def test_analysis_identification_exposed_in_response(
    client: AsyncClient, db_session
):
    """Analysis response includes identification fields."""
    await _register_patient(client)

    scan = await _upload_png(client)  # category "Chest X-ray"

    analysis = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert analysis.status_code == 200
    data = analysis.json()

    assert "identifiedRegion" in data
    assert "identificationSource" in data
    assert "identificationStatus" in data
    assert "identificationMessage" in data

    assert data["identifiedRegion"] == "chest"
    assert data["identificationSource"] == "provided_category"
    assert data["identificationStatus"] == "provided_category"
    assert data["identificationMessage"] is not None


@pytest.mark.asyncio
async def test_analysis_unknown_category_identification_fields(
    client: AsyncClient, db_session
):
    """Unknown category analysis response shows unidentified identification."""
    await _register_patient(client)

    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.png", _png_bytes(), "image/png")},
        data={"scanCategory": "MRI Brain"},
    )
    assert response.status_code == 201
    scan = response.json()

    analysis = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert analysis.status_code == 200
    data = analysis.json()

    assert data["status"] == "model_unavailable"
    assert data["identifiedRegion"] is None
    assert data["identificationSource"] is None
    assert data["identificationStatus"] == "unidentified"
    assert data["identificationMessage"] is not None
    assert data["predictedClass"] is None
    assert data["confidence"] is None
    assert data["confidenceValues"] is None
    assert data["findings"] is None


@pytest.mark.asyncio
async def test_analysis_no_cross_region_model_fallback(
    client: AsyncClient, db_session
):
    """A model for one region is never used for another region's scan."""
    await _register_patient(client)

    # Upload a hand scan
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.png", _png_bytes(), "image/png")},
        data={"scanCategory": "Hand X-ray"},
    )
    assert response.status_code == 201
    scan = response.json()

    analysis = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert analysis.status_code == 200
    data = analysis.json()

    # No weights configured → model_unavailable, but identification is correct
    assert data["status"] == "model_unavailable"
    assert data["identifiedRegion"] == "hand"
    assert data["identificationSource"] == "provided_category"
    assert data["identificationStatus"] == "provided_category"
    assert data["modelIdentifier"] is None
    assert data["predictedClass"] is None
    assert data["confidence"] is None


@pytest.mark.asyncio
async def test_analysis_identification_does_not_leak_across_retries(
    client: AsyncClient, db_session
):
    """Re-running analysis preserves the same identification result."""
    await _register_patient(client)
    scan = await _upload_png(client)

    first = (await client.post(f"/patient/scans/{scan['id']}/analysis")).json()
    second = (await client.post(f"/patient/scans/{scan['id']}/analysis")).json()

    assert first["identifiedRegion"] == second["identifiedRegion"]
    assert first["identificationSource"] == second["identificationSource"]
    assert first["identificationStatus"] == second["identificationStatus"]


# ---------------------------------------------------------------------------
# Hosted chest X-ray model adapter tests (mocked HTTP)
# ---------------------------------------------------------------------------


def _make_mock_response(status_code: int, json_data=None, text: str = ""):
    if json_data is not None:
        return httpx.Response(status_code, json=json_data)
    return httpx.Response(status_code, text=text)


class _MockAsyncClient:
    def __init__(self, responses: dict[str, httpx.Response]):
        self.responses = responses
        self.calls: list[tuple[str, dict]] = []

    async def post(self, url: str, **kwargs):
        self.calls.append((str(url), kwargs))
        url_str = str(url)
        # Exact match first
        if url_str in self.responses:
            return self.responses[url_str]
        # Substring match for base URL patterns
        for pattern, resp in self.responses.items():
            if pattern in url_str:
                return resp
        # Fallback: if only one response configured, return it
        if len(self.responses) == 1:
            return next(iter(self.responses.values()))
        # Default 404 response
        return httpx.Response(404, json={"detail": "Not found"})

    async def aclose(self):
        pass


def _hosted_scores_dict() -> dict[str, float]:
    return {
        "Atelectasis": 0.10,
        "Cardiomegaly": 0.05,
        "Consolidation": 0.02,
        "Edema": 0.01,
        "Enlarged Cardiomediastinum": 0.03,
        "Fracture": 0.00,
        "Lung Lesion": 0.01,
        "Lung Opacity": 0.04,
        "No Finding": 0.92,
        "Pleural Effusion": 0.03,
        "Pleural Other": 0.00,
        "Pneumonia": 0.05,
        "Pneumothorax": 0.01,
        "Support Devices": 0.02,
        "Airspace Opacity": 0.03,
        "Broniectasis": 0.00,
        "Interstitial Lung Disease": 0.01,
        "Mass": 0.00,
    }


@pytest.mark.asyncio
async def test_hosted_adapter_disabled_when_not_enabled(monkeypatch):
    from app.ai.hosted_model import reset_hosted_adapter, get_hosted_adapter

    await reset_hosted_adapter()
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_ENABLED", False)
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_API_KEY", "")
    adapter = get_hosted_adapter()
    assert adapter is None


@pytest.mark.asyncio
async def test_hosted_adapter_disabled_when_no_api_key(monkeypatch):
    from app.ai.hosted_model import reset_hosted_adapter, get_hosted_adapter

    await reset_hosted_adapter()
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_ENABLED", True)
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_API_KEY", "")
    adapter = get_hosted_adapter()
    assert adapter is None


@pytest.mark.asyncio
async def test_hosted_adapter_successful_inference():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    scores = _hosted_scores_dict()
    mock_client = _MockAsyncClient({
        "https://example.ngrok.io/predict": _make_mock_response(
            200, json_data={"success": True, "scores": scores}
        ),
    })
    adapter._client = mock_client

    result = await adapter.infer(b"fake-image-bytes", "chest.png")

    assert result.model_identifier == "torchxrayvision/densenet121-res224-all"
    assert result.model_version == "hosted-kaggle"
    assert result.predicted_class == "No Finding"
    assert abs(result.confidence - 0.92) < 1e-6
    assert len(result.confidence_values) == 18
    assert result.confidence_values.get("No Finding") == 0.92
    assert result.confidence_values.get("Pneumonia") == 0.05
    assert result.heatmap_url is None
    assert "not a medical diagnosis" in result.findings.lower()

    # Verify request format
    assert len(mock_client.calls) == 1
    url, kwargs = mock_client.calls[0]
    assert url == "https://example.ngrok.io/predict"
    assert "files" in kwargs
    assert "headers" in kwargs
    assert kwargs["headers"]["X-API-Key"] == "test-api-key"
    assert kwargs["headers"]["ngrok-skip-browser-warning"] == "true"


@pytest.mark.asyncio
async def test_hosted_adapter_non_ngrok_url_no_extra_header():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://api.example.com",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    scores = _hosted_scores_dict()
    mock_client = _MockAsyncClient({
        "https://api.example.com/predict": _make_mock_response(
            200, json_data={"success": True, "scores": scores}
        ),
    })
    adapter._client = mock_client

    result = await adapter.infer(b"fake-image-bytes", "chest.png")

    assert result.predicted_class == "No Finding"
    url, kwargs = mock_client.calls[0]
    assert "ngrok-skip-browser-warning" not in kwargs["headers"]


@pytest.mark.asyncio
async def test_hosted_adapter_connection_failure():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    async def mock_post(*args, **kwargs):
        raise httpx.ConnectError("Connection refused")

    adapter._client = type("MockClient", (), {"post": mock_post, "aclose": lambda: None})()

    with pytest.raises(HostedModelAdapterError, match="Could not connect"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_timeout():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    async def mock_post(*args, **kwargs):
        raise httpx.TimeoutException("Request timed out")

    adapter._client = type("MockClient", (), {"post": mock_post, "aclose": lambda: None})()

    with pytest.raises(HostedModelAdapterError, match="Timeout"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_http_error():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    mock_client = _MockAsyncClient({
        "https://example.ngrok.io/predict": _make_mock_response(
            500, text="Internal Server Error"
        ),
    })
    adapter._client = mock_client

    with pytest.raises(HostedModelAdapterError, match="status 500"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_invalid_json():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    mock_client = _MockAsyncClient({
        "https://example.ngrok.io/predict": _make_mock_response(
            200, text="not json"
        ),
    })
    adapter._client = mock_client

    with pytest.raises(HostedModelAdapterError, match="Invalid JSON"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_missing_success():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    mock_client = _MockAsyncClient({
        "https://example.ngrok.io/predict": _make_mock_response(
            200, json_data={"scores": _hosted_scores_dict()}
        ),
    })
    adapter._client = mock_client

    with pytest.raises(HostedModelAdapterError, match="success=false or missing"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_success_false():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    mock_client = _MockAsyncClient({
        "https://example.ngrok.io/predict": _make_mock_response(
            200, json_data={"success": False, "error": "model failed"}
        ),
    })
    adapter._client = mock_client

    with pytest.raises(HostedModelAdapterError, match="success=false or missing"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_missing_scores():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    mock_client = _MockAsyncClient({
        "https://example.ngrok.io/predict": _make_mock_response(
            200, json_data={"success": True}
        ),
    })
    adapter._client = mock_client

    with pytest.raises(HostedModelAdapterError, match="missing valid scores"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_empty_scores():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    mock_client = _MockAsyncClient({
        "https://example.ngrok.io/predict": _make_mock_response(
            200, json_data={"success": True, "scores": {}}
        ),
    })
    adapter._client = mock_client

    with pytest.raises(HostedModelAdapterError, match="missing valid scores"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_invalid_score_label():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    mock_client = _MockAsyncClient({
        "https://example.ngrok.io/predict": _make_mock_response(
            200, json_data={"success": True, "scores": {"invalid@label": 0.5}}
        ),
    })
    adapter._client = mock_client

    with pytest.raises(HostedModelAdapterError, match="Invalid score label"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_invalid_score_value():
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    mock_client = _MockAsyncClient({
        "https://example.ngrok.io/predict": _make_mock_response(
            200, json_data={"success": True, "scores": {"Normal": "not-a-number"}}
        ),
    })
    adapter._client = mock_client

    with pytest.raises(HostedModelAdapterError, match="Invalid score value"):
        await adapter.infer(b"fake-image-bytes", "chest.png")


@pytest.mark.asyncio
async def test_hosted_adapter_parse_18_scores():
    from app.ai.hosted_model import HostedChestModelAdapter

    adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    scores = _hosted_scores_dict()
    assert len(scores) == 18
    assert abs(scores["No Finding"] - 0.92) < 1e-6
    assert abs(scores["Pneumonia"] - 0.05) < 1e-6
    assert abs(scores["Atelectasis"] - 0.10) < 1e-6


@pytest.mark.asyncio
async def test_chest_region_uses_hosted_adapter_when_enabled(
    monkeypatch, client: AsyncClient, db_session
):
    """End-to-end: chest scan with hosted adapter enabled returns real results."""
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_ENABLED", True)
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_API_KEY", "test-token")

    # Create a mock adapter and inject it
    mock_adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-token",
        timeout_seconds=10.0,
    )

    async def mock_infer(image_bytes: bytes, filename: str):
        from app.ai.hosted_model import HostedModelResult

        return HostedModelResult(
            predicted_class="No Finding",
            confidence=0.92,
            confidence_values=_hosted_scores_dict(),
            findings="Hosted model prediction: No Finding",
            heatmap_url="https://example.ngrok.io/heatmap.png",
            model_identifier="torchxrayvision/densenet121-res224-all",
            model_version="hosted-kaggle",
        )

    monkeypatch.setattr(mock_adapter, "infer", mock_infer)
    monkeypatch.setattr(
        "app.api.v1.analysis.get_hosted_adapter", lambda: mock_adapter
    )

    await _register_patient(client)
    scan = await _upload_png(client)  # category "Chest X-ray"

    analysis = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert analysis.status_code == 200
    data = analysis.json()

    assert data["status"] == "completed"
    assert data["identifiedRegion"] == "chest"
    assert data["identificationSource"] == "provided_category"
    assert data["modelIdentifier"] == "torchxrayvision/densenet121-res224-all"
    assert data["modelVersion"] == "hosted-kaggle"
    assert data["predictedClass"] == "No Finding"
    assert abs(data["confidence"] - 0.92) < 1e-6
    assert data["heatmapUrl"] == "https://example.ngrok.io/heatmap.png"
    assert data["findings"] == "Hosted model prediction: No Finding"
    assert len(data["confidenceValues"]) == 18
    assert data["confidenceValues"]["No Finding"] == 0.92
    assert data["confidenceValues"]["Pneumonia"] == 0.05
    assert data["confidenceValues"]["Support Devices"] == 0.02


@pytest.mark.asyncio
async def test_chest_hosted_inference_failure_without_local_weights(
    monkeypatch, client: AsyncClient, db_session, caplog
):
    """Hosted failure without local weights -> safe model_unavailable + log."""
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_ENABLED", True)
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_API_KEY", "test-api-key-secret")

    mock_adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key-secret",
        timeout_seconds=10.0,
    )

    async def failing_infer(image_bytes: bytes, filename: str):
        raise HostedModelAdapterError(
            "Hosted model request failed: ConnectError: "
            "Bearer test-api-key-secret at "
            "https://example.ngrok.io/predict?token=abc123 "
            "for upload xray.png"
        )

    monkeypatch.setattr(mock_adapter, "infer", failing_infer)
    monkeypatch.setattr(
        "app.api.v1.analysis.get_hosted_adapter", lambda: mock_adapter
    )

    caplog.set_level(logging.WARNING)

    await _register_patient(client)
    scan = await _upload_png(client)

    response = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "model_unavailable"
    assert data["identifiedRegion"] == "chest"
    assert data["identificationSource"] == "provided_category"
    assert data["modelIdentifier"] is None
    assert data["predictedClass"] is None
    assert "hosted inference failed" in data["errorMessage"].lower()
    assert "not configured" not in data["errorMessage"].lower()
    assert "Traceback" not in data["errorMessage"]
    assert "test-api-key-secret" not in data["errorMessage"]

    log_text = "\n".join(record.getMessage() for record in caplog.records)
    assert "HostedModelAdapterError" in log_text
    assert "Hosted model request failed" in log_text
    assert "Bearer <redacted>" in log_text
    assert "test-api-key-secret" not in log_text
    assert "abc123" not in log_text
    assert "xray.png" not in log_text


@pytest.mark.asyncio
async def test_chest_hosted_inference_failure_falls_back_to_local_weights(
    monkeypatch, client: AsyncClient, db_session, tmp_path
):
    """Hosted failure falls back to local chest weights when present."""
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )
    from app.ai.model import REGION_MODEL_CONFIGS, RegionModelConfig

    await reset_hosted_adapter()
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_ENABLED", True)
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_API_KEY", "test-api-key")

    weights_path = tmp_path / "chest-weights.onnx"
    weights_path.write_bytes(b"placeholder")
    monkeypatch.setitem(
        REGION_MODEL_CONFIGS,
        "chest",
        RegionModelConfig(
            region="chest",
            model_id="chest-xray-v1",
            model_version="1.0.0",
            task="classification",
            weights_path=str(weights_path),
            gradcam_supported=False,
        ),
    )

    class StubModel:
        identifier = "chest-xray-v1"
        version = "1.0.0"

        def predict(self, array):
            return "No Finding", 0.88, {"No Finding": 0.88, "Pneumonia": 0.12}

    monkeypatch.setattr(get_model_registry(), "load", lambda region: StubModel())

    mock_adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-api-key",
        timeout_seconds=10.0,
    )

    async def failing_infer(image_bytes: bytes, filename: str):
        raise HostedModelAdapterError("Hosted model request failed: ConnectError")

    monkeypatch.setattr(mock_adapter, "infer", failing_infer)
    monkeypatch.setattr(
        "app.api.v1.analysis.get_hosted_adapter", lambda: mock_adapter
    )

    await _register_patient(client)
    scan = await _upload_png(client)

    response = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "completed"
    assert data["identifiedRegion"] == "chest"
    assert data["modelIdentifier"] == "chest-xray-v1"
    assert data["modelVersion"] == "1.0.0"
    assert data["predictedClass"] == "No Finding"
    assert abs(data["confidence"] - 0.88) < 1e-6
    assert data["heatmapUrl"] is None


@pytest.mark.asyncio
async def test_other_regions_stay_unavailable_when_hosted_enabled(
    monkeypatch, client: AsyncClient, db_session
):
    """Non-chest regions remain model_unavailable even when hosted adapter enabled."""
    from app.ai.hosted_model import reset_hosted_adapter

    await reset_hosted_adapter()
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_ENABLED", True)
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_API_KEY", "test-api-key")

    await _register_patient(client)

    # Upload a hand scan
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.png", _png_bytes(), "image/png")},
        data={"scanCategory": "Hand X-ray"},
    )
    assert response.status_code == 201
    scan = response.json()

    analysis = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert analysis.status_code == 200
    data = analysis.json()

    assert data["status"] == "model_unavailable"
    assert data["identifiedRegion"] == "hand"
    assert data["modelIdentifier"] is None
    assert data["predictedClass"] is None
    assert "hosted inference failed" in data["errorMessage"].lower()
    assert "not configured" not in data["errorMessage"].lower()
    assert "Traceback" not in data["errorMessage"]
    assert "test-token-secret" not in data["errorMessage"]

    log_text = "\n".join(record.getMessage() for record in caplog.records)
    assert "HostedModelAdapterError" in log_text
    assert "Hosted model request failed" in log_text
    assert "Bearer <redacted>" in log_text
    assert "test-token-secret" not in log_text
    assert "abc123" not in log_text
    assert "xray.png" not in log_text


@pytest.mark.asyncio
async def test_chest_hosted_inference_failure_falls_back_to_local_weights(
    monkeypatch, client: AsyncClient, db_session, tmp_path
):
    """Hosted failure falls back to local chest weights when present."""
    from app.ai.hosted_model import (
        HostedChestModelAdapter,
        HostedModelAdapterError,
        reset_hosted_adapter,
    )

    await reset_hosted_adapter()
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_ENABLED", True)
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_API_KEY", "test-token")

    weights_path = tmp_path / "chest-weights.onnx"
    weights_path.write_bytes(b"placeholder")
    monkeypatch.setitem(
        REGION_MODEL_CONFIGS,
        "chest",
        RegionModelConfig(
            region="chest",
            model_id="chest-xray-v1",
            model_version="1.0.0",
            task="classification",
            weights_path=str(weights_path),
            gradcam_supported=False,
        ),
    )

    class StubModel:
        identifier = "chest-xray-v1"
        version = "1.0.0"

        def predict(self, array):
            return "No Finding", 0.88, {"No Finding": 0.88, "Pneumonia": 0.12}

    monkeypatch.setattr(get_model_registry(), "load", lambda region: StubModel())

    mock_adapter = HostedChestModelAdapter(
        base_url="https://example.ngrok.io",
        api_key="test-token",
        timeout_seconds=10.0,
    )

    async def failing_infer(image_bytes: bytes, filename: str):
        raise HostedModelAdapterError("Hosted model request failed: ConnectError")

    monkeypatch.setattr(mock_adapter, "infer", failing_infer)
    monkeypatch.setattr(
        "app.api.v1.analysis.get_hosted_adapter", lambda: mock_adapter
    )

    await _register_patient(client)
    scan = await _upload_png(client)

    response = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "completed"
    assert data["identifiedRegion"] == "chest"
    assert data["modelIdentifier"] == "chest-xray-v1"
    assert data["modelVersion"] == "1.0.0"
    assert data["predictedClass"] == "No Finding"
    assert abs(data["confidence"] - 0.88) < 1e-6
    assert data["heatmapUrl"] is None


@pytest.mark.parametrize(
    ("message", "secret"),
    [
        ("Bearer hf_secret_value", "hf_secret_value"),
        ("X-HF-Authorization: hf_secret_value", "hf_secret_value"),
        ("https://user:pass@example.com/predict?token=abc", "pass"),
        ("data:image/png;base64,QUJDREVGR0g=", "QUJDREVGR0g="),
    ],
)
def test_sanitize_hosted_error_redacts_secrets(message: str, secret: str):
    from app.api.v1.analysis import _sanitize_hosted_error

    sanitized = _sanitize_hosted_error(RuntimeError(message))
    assert "<redacted>" in sanitized
    assert secret not in sanitized


@pytest.mark.asyncio
async def test_other_regions_stay_unavailable_when_hosted_enabled(
    monkeypatch, client: AsyncClient, db_session
):
    """Non-chest regions remain model_unavailable even when hosted adapter enabled."""
    from app.ai.hosted_model import reset_hosted_adapter

    await reset_hosted_adapter()
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_ENABLED", True)
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_API_KEY", "test-token")

    await _register_patient(client)

    # Upload a hand scan
    response = await client.post(
        "/patient/scans/upload",
        files={"file": ("xray.png", _png_bytes(), "image/png")},
        data={"scanCategory": "Hand X-ray"},
    )
    assert response.status_code == 201
    scan = response.json()

    analysis = await client.post(f"/patient/scans/{scan['id']}/analysis")
    assert analysis.status_code == 200
    data = analysis.json()

    assert data["status"] == "model_unavailable"
    assert data["identifiedRegion"] == "hand"
    assert data["modelIdentifier"] is None
    assert data["predictedClass"] is None