"""Hosted chest X-ray model inference adapter for MediCue AI.

Connects to an externally hosted chest X-ray inference endpoint via direct HTTP.
Does not download model weights or run inference locally. Only active when
explicitly enabled via configuration. Uses a direct /predict endpoint instead
of the Hugging Face Gradio API.

External processing is explicitly opt-in and disabled by default for real
patient scans. No patient image contents or sensitive data are logged.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import mimetypes
from dataclasses import dataclass
from typing import Any

import httpx

from app.ai.errors import ModelUnavailableError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class HostedModelResult:
    """Result from hosted chest X-ray model inference."""

    predicted_class: str
    confidence: float
    confidence_values: dict[str, float]
    findings: str
    heatmap_url: str | None
    model_identifier: str
    model_version: str


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class HostedGradCamResult:
    """Genuine Grad-CAM heatmap returned by the hosted chest X-ray service."""

    pathology: str
    image_bytes: bytes
    target_layer: str | None = None
    score: float | None = None


class HostedModelAdapterError(ModelUnavailableError):
    """Raised when the hosted model adapter cannot produce a result."""


def _validate_score_name(name: str) -> bool:
    """Check that a score label contains only safe characters.

    Prevents injection of unexpected label names. Allows alphanumeric,
    underscore, hyphen, slash, and space.
    """
    return bool(name) and all(c.isalnum() or c in "_-/ " for c in name)


def _validate_score_value(value: float) -> bool:
    """Check that a score value is a finite number."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return False
    return not (f != f or f == float("inf") or f == float("-inf"))


def _detect_image_content_type(filename: str, image_bytes: bytes) -> str:
    """Detect PNG/JPEG MIME type from magic bytes or filename for multipart upload."""
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    lower = (filename or "").lower()
    if lower.endswith(".png"):
        return "image/png"
    if lower.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    guessed, _ = mimetypes.guess_type(filename or "")
    return guessed or "application/octet-stream"


async def _post_predict(
    base_url: str,
    api_key: str,
    image_bytes: bytes,
    filename: str,
    timeout: float,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Send direct POST to the hosted inference endpoint.

    Sends the image as a multipart form field ``file`` and
    authenticates via ``X-API-Key`` header. Does NOT put the API key
    in the URL, logs, or any returned message.

    For ngrok tunnels, adds ``ngrok-skip-browser-warning`` header to
    bypass the browser warning page.

    If ``client`` is provided, it will be used for the request (for testing).
    Otherwise a new client is created and closed after the request.

    Returns the parsed JSON response dict.
    Raises ``HostedModelAdapterError`` on connection failure, timeout,
    HTTP error, or invalid response.
    """
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=httpx.Timeout(timeout))
    try:
        content_type = _detect_image_content_type(filename, image_bytes)
        files = {"file": (filename, image_bytes, content_type)}
        headers = {"X-API-Key": api_key} if api_key else {}
        # ngrok tunnels require this header to skip the browser warning page
        if "ngrok" in base_url.lower():
            headers["ngrok-skip-browser-warning"] = "true"
        response = await client.post(f"{base_url.rstrip('/')}/predict", files=files, headers=headers)
    except httpx.ConnectError as exc:
        raise HostedModelAdapterError(
            f"Could not connect to hosted inference endpoint: {type(exc).__name__}"
        ) from exc
    except httpx.TimeoutException as exc:
        raise HostedModelAdapterError(
            f"Timeout contacting hosted inference endpoint"
        ) from exc
    except httpx.RequestError as exc:
        raise HostedModelAdapterError(
            f"Request to hosted inference endpoint failed: {type(exc).__name__}"
        ) from exc
    finally:
        if owns_client:
            await client.aclose()

    if response.status_code >= 400:
        raise HostedModelAdapterError(
            f"Hosted inference endpoint returned status {response.status_code}"
        )

    try:
        data = response.json()
    except json.JSONDecodeError as exc:
        raise HostedModelAdapterError(
            f"Invalid JSON response from hosted inference endpoint"
        ) from exc

    return data


async def _post_gradcam(
    base_url: str,
    api_key: str,
    image_bytes: bytes,
    filename: str,
    pathology: str,
    timeout: float,
    client: httpx.AsyncClient | None = None,
) -> HostedGradCamResult:
    """Request a genuine Grad-CAM heatmap from ``POST {base_url}/gradcam``.

    Accepts either direct ``image/png`` bytes or a JSON object containing
    ``success: true`` and ``heatmap_base64`` (PNG). Strictly validates PNG
    magic bytes and never fabricates heatmaps on failure.
    """
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=httpx.Timeout(timeout))
    try:
        content_type = _detect_image_content_type(filename, image_bytes)
        files = {"file": (filename, image_bytes, content_type)}
        form_data = {"pathology": pathology}
        headers = {"X-API-Key": api_key} if api_key else {}
        if "ngrok" in base_url.lower():
            headers["ngrok-skip-browser-warning"] = "true"
        response = await client.post(
            f"{base_url.rstrip('/')}/gradcam",
            files=files,
            data=form_data,
            headers=headers,
        )
    except httpx.ConnectError as exc:
        raise HostedModelAdapterError(
            f"Could not connect to hosted Grad-CAM endpoint: {type(exc).__name__}"
        ) from exc
    except httpx.TimeoutException as exc:
        raise HostedModelAdapterError(
            "Timeout contacting hosted Grad-CAM endpoint"
        ) from exc
    except httpx.RequestError as exc:
        raise HostedModelAdapterError(
            f"Request to hosted Grad-CAM endpoint failed: {type(exc).__name__}"
        ) from exc
    finally:
        if owns_client:
            await client.aclose()

    if response.status_code in (404, 405, 501):
        raise HostedModelAdapterError(
            "Hosted inference service does not yet expose the /gradcam endpoint."
        )
    if response.status_code >= 400:
        raise HostedModelAdapterError(
            f"Hosted Grad-CAM endpoint returned status {response.status_code}"
        )

    resp_content_type = (response.headers.get("content-type") or "").lower()
    if resp_content_type.startswith("image/png"):
        png_bytes = response.content
        if not png_bytes.startswith(PNG_MAGIC):
            raise HostedModelAdapterError(
                "Hosted Grad-CAM endpoint returned invalid PNG bytes."
            )
        return HostedGradCamResult(
            pathology=pathology,
            image_bytes=png_bytes,
            target_layer=response.headers.get("x-target-layer") or None,
            score=None,
        )

    try:
        data = response.json()
    except json.JSONDecodeError as exc:
        raise HostedModelAdapterError(
            "Invalid JSON response from hosted Grad-CAM endpoint"
        ) from exc

    if not isinstance(data, dict) or data.get("success") is not True:
        raise HostedModelAdapterError(
            "Hosted Grad-CAM endpoint reported success=false or missing"
        )

    encoded = data.get("heatmap_base64")
    if not isinstance(encoded, str) or not encoded.strip():
        raise HostedModelAdapterError(
            "Hosted Grad-CAM response missing heatmap_base64 data"
        )
    encoded_clean = encoded.strip()
    if encoded_clean.startswith("data:"):
        parts = encoded_clean.split(",", 1)
        if len(parts) != 2 or not parts[1].strip():
            raise HostedModelAdapterError(
                "Hosted Grad-CAM response contained malformed data URI"
            )
        encoded_clean = parts[1].strip()

    try:
        png_bytes = base64.b64decode(encoded_clean, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HostedModelAdapterError(
            "Hosted Grad-CAM response contained invalid base64 data"
        ) from exc

    if not png_bytes.startswith(PNG_MAGIC):
        raise HostedModelAdapterError(
            "Hosted Grad-CAM response did not contain a valid PNG image"
        )

    raw_score = data.get("score")
    score = float(raw_score) if raw_score is not None and _validate_score_value(raw_score) else None
    target_layer = data.get("target_layer")
    if not isinstance(target_layer, str) or not target_layer.strip():
        target_layer = None

    returned_pathology = data.get("pathology")
    resolved_pathology = (
        returned_pathology.strip()
        if isinstance(returned_pathology, str) and returned_pathology.strip()
        else pathology
    )

    return HostedGradCamResult(
        pathology=resolved_pathology,
        image_bytes=png_bytes,
        target_layer=target_layer,
        score=score,
    )


class HostedChestModelAdapter:
    """Adapter for a hosted chest X-ray inference endpoint.

    Only used when ``HOSTED_CHEST_MODEL_ENABLED`` is True and
    ``HOSTED_CHEST_MODEL_API_KEY`` is configured. All other regions
    remain ``model_unavailable``.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        timeout_seconds: float = 180.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self._client: httpx.AsyncClient | None = None

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/octet-stream"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers

    async def infer(self, image_bytes: bytes, filename: str) -> HostedModelResult:
        """Run hosted inference on the provided image bytes.

        Sends the image to ``POST {base_url}/predict`` as a multipart
        form field ``file`` and authenticates with ``X-API-Key``.

        Returns a ``HostedModelResult`` containing the model's prediction.
        Raises ``HostedModelAdapterError`` if the endpoint is unavailable,
        the response is invalid, or the scores cannot be parsed.
        """
        # Use the adapter's persistent client if available, otherwise create a new one
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(self.timeout_seconds))

        data = await _post_predict(
            self.base_url,
            self.api_key,
            image_bytes,
            filename,
            self.timeout_seconds,
            client=self._client,
        )

        # Validate top-level structure
        if not isinstance(data, dict):
            raise HostedModelAdapterError("Hosted inference response is not a JSON object")

        success = data.get("success")
        if success is None or success is not True:
            raise HostedModelAdapterError("Hosted inference reported success=false or missing")

        scores = data.get("scores")
        if not isinstance(scores, dict) or len(scores) == 0:
            raise HostedModelAdapterError("Hosted inference response missing valid scores dictionary")

        # Validate score names and values
        valid_scores: dict[str, float] = {}
        for label, value in scores.items():
            if not _validate_score_name(str(label)):
                raise HostedModelAdapterError(f"Invalid score label: {label}")
            if not _validate_score_value(value):
                raise HostedModelAdapterError(f"Invalid score value for {label}: {value}")
            valid_scores[str(label)] = float(value)

        if not valid_scores:
            raise HostedModelAdapterError("Hosted inference returned no valid scores")

        # Determine predicted class and confidence
        predicted_class = max(valid_scores, key=valid_scores.get)
        confidence = valid_scores[predicted_class]

        # Build findings statement (research-only, not a diagnosis)
        findings = (
            "Model prediction for research only. "
            "This AI output is not a medical diagnosis and should not be used "
            "for clinical decision-making."
        )

        # 18 pathology labels from densenet121-res224-all; use whatever
        # the endpoint provides — the caller (analysis.py) will adapt.
        model_identifier = "torchxrayvision/densenet121-res224-all"
        model_version = "hosted-kaggle"
        heatmap_url: str | None = None

        return HostedModelResult(
            predicted_class=predicted_class,
            confidence=confidence,
            confidence_values=valid_scores,
            findings=findings,
            heatmap_url=heatmap_url,
            model_identifier=model_identifier,
            model_version=model_version,
        )

    async def infer_gradcam(
        self,
        image_bytes: bytes,
        filename: str,
        pathology: str,
    ) -> HostedGradCamResult:
        """Request a genuine Grad-CAM PNG heatmap for a specific pathology."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(self.timeout_seconds))

        return await _post_gradcam(
            self.base_url,
            self.api_key,
            image_bytes,
            filename,
            pathology,
            self.timeout_seconds,
            client=self._client,
        )


# Module-level singleton (created lazily by get_hosted_adapter).
_adapter: HostedChestModelAdapter | None = None


def get_hosted_adapter() -> HostedChestModelAdapter | None:
    """Return the hosted adapter if enabled, else None."""
    global _adapter
    if _adapter is None:
        from app.core.config import settings

        if not settings.HOSTED_CHEST_MODEL_ENABLED:
            return None
        if not settings.HOSTED_CHEST_MODEL_API_KEY:
            return None
        _adapter = HostedChestModelAdapter(
            base_url=settings.HOSTED_CHEST_MODEL_URL,
            api_key=settings.HOSTED_CHEST_MODEL_API_KEY,
            timeout_seconds=settings.HOSTED_CHEST_MODEL_TIMEOUT_SECONDS,
        )
    return _adapter


async def reset_hosted_adapter() -> None:
    """Reset the module-level adapter (for testing)."""
    global _adapter
    adapter = _adapter
    _adapter = None
    if adapter is not None:
        try:
            await adapter.close()
        except Exception:
            pass
