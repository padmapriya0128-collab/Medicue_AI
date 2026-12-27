import base64
import io
from uuid import UUID

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import select

from app.ai import hosted_model
from app.ai.hosted_model import (
    HostedChestModelAdapter,
    HostedGradCamResult,
    HostedModelAdapterError,
    _post_gradcam,
    reset_hosted_adapter,
)
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models.user import AIAnalysis, Scan
from app.services.comparison import TORCHXRAYVISION_PATHOLOGY_LABELS

PASSWORD = "Password123"


def _png_bytes(color=(120, 40, 20), size=(16, 16)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _scores_map(top_label: str = "Effusion", top_score: float = 0.72) -> dict[str, float]:
    scores = {label: 0.15 for label in TORCHXRAYVISION_PATHOLOGY_LABELS}
    scores[top_label] = top_score
    scores["Cardiomegaly"] = 0.58
    return scores


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_ENABLED", True)
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_URL", "https://example.ngrok-free.dev")
    monkeypatch.setattr(settings, "HOSTED_CHEST_MODEL_API_KEY", "test-key")
    yield tmp_path / "uploads"


async def _register_and_seed_chest_scan(
    client: AsyncClient, email: str, scores: dict[str, float] | None = None
) -> str:
    reg = await client.post(
        "/patient/auth/register",
        json={
            "fullName": "Test Patient",
            "email": email,
            "phone": "+919000000001",
            "password": PASSWORD,
            "confirmPassword": PASSWORD,
        },
    )
    assert reg.status_code == 201
    login = await client.post(
        "/patient/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert login.status_code == 200

    upload = await client.post(
        "/patient/scans/upload",
        data={
            "title": "Synthetic Chest X-ray",
            "scanCategory": "chest-xray",
            "modality": "X-ray",
        },
        files={"file": ("synthetic.png", _png_bytes((80, 80, 80)), "image/png")},
    )
    assert upload.status_code == 201
    scan_id = upload.json()["id"]

    score_map = scores or _scores_map()
    top_label = max(score_map, key=score_map.get)

    async with AsyncSessionLocal() as db:
        scan_res = await db.execute(select(Scan).where(Scan.id == UUID(scan_id)))
        scan = scan_res.scalar_one()
        analysis = AIAnalysis(
            scan_id=scan.id,
            patient_id=scan.patient_id,
            model_identifier="torchxrayvision/densenet121-res224-all",
            model_version="hosted-kaggle",
            status="completed",
            predicted_class=top_label,
            confidence=score_map[top_label],
            confidence_values=score_map,
            findings="Model prediction for research only.",
        )
        db.add(analysis)
        await db.commit()

    return scan_id


@pytest.mark.asyncio
async def test_post_gradcam_parses_base64_json_and_sends_headers():
    heatmap_png = _png_bytes((220, 30, 10))
    encoded = base64.b64encode(heatmap_png).decode("ascii")
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("X-API-Key")
        captured["ngrok_skip"] = request.headers.get("ngrok-skip-browser-warning")
        return httpx.Response(
            200,
            json={
                "success": True,
                "pathology": "Effusion",
                "score": 0.72,
                "target_layer": "features.norm5",
                "heatmap_base64": encoded,
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as mock_client:
        result = await _post_gradcam(
            "https://demo.ngrok-free.dev",
            "secret-key",
            _png_bytes(),
            "xray.png",
            "Effusion",
            30.0,
            client=mock_client,
        )

    assert captured["url"] == "https://demo.ngrok-free.dev/gradcam"
    assert captured["api_key"] == "secret-key"
    assert captured["ngrok_skip"] == "true"
    assert result.pathology == "Effusion"
    assert result.image_bytes == heatmap_png
    assert result.target_layer == "features.norm5"
    assert result.score == pytest.approx(0.72)


@pytest.mark.asyncio
async def test_post_gradcam_accepts_raw_png_response():
    heatmap_png = _png_bytes((10, 200, 50))

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=heatmap_png,
            headers={
                "content-type": "image/png",
                "x-target-layer": "features.denseblock4.denselayer16.conv2",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        result = await _post_gradcam(
            "https://demo.example.com",
            "secret-key",
            _png_bytes(),
            "xray.png",
            "Cardiomegaly",
            30.0,
            client=mock_client,
        )

    assert result.pathology == "Cardiomegaly"
    assert result.image_bytes == heatmap_png
    assert result.target_layer == "features.denseblock4.denselayer16.conv2"


@pytest.mark.asyncio
async def test_post_gradcam_rejects_404_and_invalid_payload():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(404))
    ) as mock_client:
        with pytest.raises(HostedModelAdapterError, match="/gradcam"):
            await _post_gradcam(
                "https://demo.example.com",
                "k",
                _png_bytes(),
                "xray.png",
                "Effusion",
                10.0,
                client=mock_client,
            )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={"success": True, "heatmap_base64": "not-valid-png"},
            )
        )
    ) as mock_client:
        with pytest.raises(HostedModelAdapterError):
            await _post_gradcam(
                "https://demo.example.com",
                "k",
                _png_bytes(),
                "xray.png",
                "Effusion",
                10.0,
                client=mock_client,
            )


@pytest.mark.asyncio
async def test_patient_gradcam_default_and_explicit_pathology(monkeypatch, clean_tables):
    effusion_png = _png_bytes((240, 50, 10))
    cardio_png = _png_bytes((20, 90, 230))

    class FakeAdapter(HostedChestModelAdapter):
        def __init__(self):
            super().__init__("https://example.ngrok-free.dev", "test-key", 30.0)

        async def infer_gradcam(self, image_bytes: bytes, filename: str, pathology: str):
            return HostedGradCamResult(
                pathology=pathology,
                image_bytes=effusion_png if pathology == "Effusion" else cardio_png,
                target_layer="features.norm5",
                score=0.72 if pathology == "Effusion" else 0.58,
            )

    await reset_hosted_adapter()
    monkeypatch.setattr(hosted_model, "_adapter", FakeAdapter())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        scan_id = await _register_and_seed_chest_scan(client, "gradcam1@example.com")

        # Default (no pathology supplied) -> highest-scoring Effusion
        default_res = await client.post(
            f"/patient/scans/{scan_id}/analysis/gradcam",
            json={},
        )
        assert default_res.status_code == 200
        body = default_res.json()
        assert body["pathology"] == "Effusion"
        assert body["gradCamAvailable"] is True
        assert body["targetLayer"] == "features.norm5"
        assert "not a clinical diagnosis" in body["disclaimer"].lower()

        img_default = await client.get(f"/patient/scans/{scan_id}/analysis/heatmap")
        assert img_default.status_code == 200
        assert img_default.content == effusion_png

        # Explicit second pathology -> stored separately without clobbering Effusion
        cardio_res = await client.post(
            f"/patient/scans/{scan_id}/analysis/gradcam",
            json={"pathology": "Cardiomegaly"},
        )
        assert cardio_res.status_code == 200
        assert cardio_res.json()["pathology"] == "Cardiomegaly"

        img_cardio = await client.get(
            f"/patient/scans/{scan_id}/analysis/heatmap",
            params={"pathology": "Cardiomegaly"},
        )
        assert img_cardio.status_code == 200
        assert img_cardio.content == cardio_png

        img_effusion_still = await client.get(
            f"/patient/scans/{scan_id}/analysis/heatmap",
            params={"pathology": "Effusion"},
        )
        assert img_effusion_still.status_code == 200
        assert img_effusion_still.content == effusion_png

        # Invalid pathology -> 422
        invalid_res = await client.post(
            f"/patient/scans/{scan_id}/analysis/gradcam",
            json={"pathology": "MadeUpDisease"},
        )
        assert invalid_res.status_code == 422

    await reset_hosted_adapter()


@pytest.mark.asyncio
async def test_patient_gradcam_remote_unavailable_and_ownership(monkeypatch, clean_tables):
    class UnavailableAdapter(HostedChestModelAdapter):
        def __init__(self):
            super().__init__("https://example.ngrok-free.dev", "test-key", 30.0)

        async def infer_gradcam(self, image_bytes: bytes, filename: str, pathology: str):
            raise HostedModelAdapterError(
                "Hosted inference service does not yet expose the /gradcam endpoint."
            )

    await reset_hosted_adapter()
    monkeypatch.setattr(hosted_model, "_adapter", UnavailableAdapter())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        scan_id = await _register_and_seed_chest_scan(client, "owner@example.com")

        unavailable = await client.post(
            f"/patient/scans/{scan_id}/analysis/gradcam",
            json={"pathology": "Effusion"},
        )
        assert unavailable.status_code == 503
        assert "/gradcam" in unavailable.json()["detail"]

        # No fabricated heatmap file exists
        missing_hm = await client.get(f"/patient/scans/{scan_id}/analysis/heatmap")
        assert missing_hm.status_code == 404

        # Second patient cannot access the first patient's Grad-CAM endpoint
        await client.post(
            "/patient/auth/register",
            json={
                "fullName": "Other Patient",
                "email": "other@example.com",
                "phone": "+919000000002",
                "password": PASSWORD,
                "confirmPassword": PASSWORD,
            },
        )
        await client.post(
            "/patient/auth/login",
            json={"email": "other@example.com", "password": PASSWORD},
        )
        forbidden = await client.post(
            f"/patient/scans/{scan_id}/analysis/gradcam",
            json={"pathology": "Effusion"},
        )
        assert forbidden.status_code == 404

    await reset_hosted_adapter()
