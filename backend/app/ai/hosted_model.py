"""Hosted chest X-ray model inference adapter for MediCue AI.

Connects to the externally hosted Hugging Face Space
(Samer17/chest-xray-classifier-demo) via its Gradio API. Does not download
model weights or run inference locally. Only active when explicitly enabled
via configuration.

API contract (verified against /gradio_api/info):
  POST /gradio_api/upload -F "files=@file.ext"   -> returns file path
  POST /gradio_api/call/predict
    {"data": [{"path": "<path>", "meta": {"_type": "gradio.FileData"}}]}
    headers: X-HF-Authorization: Bearer <HF_TOKEN>
    -> returns {"event_id": "..."}
  GET /gradio_api/call/predict/{event_id}        -> SSE stream
    event: complete / data: <JSON outputs list>
    event: error / data: <JSON error object>

Outputs:
  0: "Prediction Scores"   (Html/string)  - 14 condition scores
  1: "Grad-CAM Overlay"    (ImageData)    - heatmap image
  2: "value_15"            (Markdown/str) - extra info

External processing is explicitly opt-in and disabled by default for real
patient scans. No patient image contents or sensitive data are logged.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.ai.errors import ModelUnavailableError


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


class HostedModelAdapterError(ModelUnavailableError):
    """Raised when the hosted model adapter cannot produce a result."""


_BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
_HF_AUTH_PATTERN = re.compile(r"(?i)(X-HF-Authorization\s*[:=]\s*)\S+")
_URL_CREDENTIALS_PATTERN = re.compile(
    r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@"
)
_URL_PATTERN = re.compile(r"(?i)\b(https?://[^\s\"']+)")
_DATA_URI_PATTERN = re.compile(r"(?i)data:[^;,]*;base64,[A-Za-z0-9+/=\s]+")


def _sanitize_error_text(
    text: str, sensitive: tuple[str, ...] = ()
) -> str:
    """Return a short error string safe to surface or log.

    Redacts HF tokens, authorization headers, URL credentials/query
    fragments, and base64 payloads, plus any supplied sensitive values
    such as the uploaded file path or original filename.
    """
    message = " ".join(text.split())
    for value in sensitive:
        if value:
            message = message.replace(value, "<redacted>")
    message = _BEARER_PATTERN.sub("Bearer <redacted>", message)
    message = _HF_AUTH_PATTERN.sub(r"\1<redacted>", message)
    message = _DATA_URI_PATTERN.sub("<redacted>", message)
    message = _URL_CREDENTIALS_PATTERN.sub(r"\1<redacted>@", message)

    def _strip_url(url: str) -> str:
        return url.split("?", 1)[0].split("#", 1)[0]

    message = _URL_PATTERN.sub(lambda match: _strip_url(match.group(1)), message)
    return message[:500]


class _IncompleteStreamError(HostedModelAdapterError):
    """Internal: the SSE stream ended before a terminal event."""


class HostedChestModelAdapter:
    """Adapter for the hosted Hugging Face Space chest X-ray classifier.

    Only used when HOSTED_CHEST_MODEL_ENABLED is True and an HF_TOKEN is
    configured. All other regions remain model_unavailable.
    """

    def __init__(
        self,
        base_url: str,
        endpoint: str = "/predict",
        timeout_seconds: float = 60.0,
        hf_token: str = "",
        max_poll_attempts: int = 30,
        poll_interval_seconds: float = 2.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.endpoint = endpoint.lstrip("/")
        self.timeout_seconds = timeout_seconds
        self.hf_token = hf_token
        self.max_poll_attempts = max_poll_attempts
        self.poll_interval_seconds = poll_interval_seconds
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds))

    async def close(self) -> None:
        await self._client.aclose()

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.hf_token:
            headers["X-HF-Authorization"] = f"Bearer {self.hf_token}"
        return headers

    async def _upload_image(self, image_bytes: bytes, filename: str) -> str:
        """Upload image bytes to the Space and return the file path."""
        files = {"files": (filename, image_bytes, "application/octet-stream")}
        try:
            response = await self._client.post(
                f"{self.base_url}/gradio_api/upload",
                files=files,
            )
        except httpx.HTTPError as exc:
            raise HostedModelAdapterError(
                f"Image upload failed: {type(exc).__name__}"
            ) from exc
        if response.status_code >= 400:
            raise HostedModelAdapterError(
                f"Image upload failed with status {response.status_code}"
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise HostedModelAdapterError(
                f"Unexpected upload response format: {type(exc).__name__}"
            ) from exc
        if isinstance(data, list) and len(data) > 0:
            return str(data[0])
        if isinstance(data, str):
            return data
        raise HostedModelAdapterError("Unexpected upload response format")

    async def _call_predict(self, file_path: str) -> str:
        """Submit a prediction job and return the Gradio event ID.

        The non-versioned queue endpoint expects the positional ``data``
        array; the endpoint has a single image input, so it is ``data[0]``.
        """
        payload = {
            "data": [
                {
                    "path": file_path,
                    "meta": {"_type": "gradio.FileData"},
                }
            ]
        }
        try:
            response = await self._client.post(
                f"{self.base_url}/gradio_api/call/{self.endpoint}",
                json=payload,
                headers=self._headers(),
            )
        except httpx.HTTPError as exc:
            raise HostedModelAdapterError(
                f"Predict call failed: {type(exc).__name__}"
            ) from exc
        if response.status_code >= 400:
            raise HostedModelAdapterError(
                f"Predict call failed with status {response.status_code}"
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise HostedModelAdapterError(
                f"Unexpected predict response format: {type(exc).__name__}"
            ) from exc
        if isinstance(data, dict) and "event_id" in data:
            return str(data["event_id"])
        raise HostedModelAdapterError("Unexpected predict response format")

    async def _poll_result(
        self, event_id: str, sensitive: tuple[str, ...] = ()
    ) -> dict[str, Any]:
        """Stream the queue result and return the final outputs payload.

        Gradio's result endpoint is an SSE stream. Heartbeat and
        intermediate events are ignored; ``complete`` is normalized to a
        dict with an ``outputs`` list and ``error`` raises a sanitized
        ``HostedModelAdapterError``. Incomplete streams are retried up to
        ``max_poll_attempts`` and then reported clearly.
        """
        last_error: HostedModelAdapterError | None = None
        for attempt in range(1, self.max_poll_attempts + 1):
            try:
                return await self._read_result_stream(event_id, sensitive)
            except _IncompleteStreamError as exc:
                last_error = exc
                if attempt < self.max_poll_attempts:
                    await asyncio.sleep(self.poll_interval_seconds)
                    continue
                raise HostedModelAdapterError(
                    f"Hosted model stream did not complete after "
                    f"{self.max_poll_attempts} attempt(s): {exc}"
                ) from exc
        if last_error is not None:
            raise last_error
        raise HostedModelAdapterError("Hosted model did not complete.")

    async def _read_result_stream(
        self, event_id: str, sensitive: tuple[str, ...] = ()
    ) -> dict[str, Any]:
        url = f"{self.base_url}/gradio_api/call/{self.endpoint}/{event_id}"
        try:
            async with self._client.stream(
                "GET",
                url,
                headers={
                    **self._headers(),
                    "Accept": "text/event-stream",
                },
            ) as response:
                if response.status_code >= 400:
                    raise HostedModelAdapterError(
                        f"Result stream failed with status {response.status_code}"
                    )
                content_type = response.headers.get("content-type", "")
                if "text/event-stream" not in content_type.lower():
                    raise HostedModelAdapterError(
                        "Unexpected result stream content type: "
                        f"{content_type or 'unknown'}"
                    )

                event: str | None = None
                data_lines: list[str] = []
                async for line in response.aiter_lines():
                    if line.startswith(":"):
                        # Comment/heartbeat line.
                        continue
                    if line.startswith("event:"):
                        event = line.split(":", 1)[1].strip()
                    elif line.startswith("data:"):
                        data_lines.append(line.split(":", 1)[1].lstrip())
                    elif line == "":
                        if event in ("complete", "error") and data_lines:
                            payload = "\n".join(data_lines)
                            if event == "complete":
                                return self._parse_complete_payload(payload)
                            raise HostedModelAdapterError(
                                "Hosted model execution error: "
                                f"{_sanitize_error_text(self._extract_error_text(payload), sensitive)}"
                            )
                        event = None
                        data_lines = []

                if event in ("complete", "error") and data_lines:
                    payload = "\n".join(data_lines)
                    if event == "complete":
                        return self._parse_complete_payload(payload)
                    raise HostedModelAdapterError(
                        "Hosted model execution error: "
                        f"{_sanitize_error_text(self._extract_error_text(payload), sensitive)}"
                    )
                raise _IncompleteStreamError(
                    "stream ended before a complete or error event"
                )
        except httpx.HTTPError as exc:
            raise _IncompleteStreamError(
                f"stream request failed: {type(exc).__name__}"
            ) from exc

    @staticmethod
    def _parse_complete_payload(payload: str) -> dict[str, Any]:
        """Normalize the SSE complete payload to ``{"outputs": [...]}``."""
        try:
            data = json.loads(payload)
        except ValueError as exc:
            raise HostedModelAdapterError(
                f"Malformed completion payload: {type(exc).__name__}"
            ) from exc
        if isinstance(data, dict) and "outputs" in data:
            return data
        if isinstance(data, list):
            # Gradio SSE sends the output list directly.
            return {"outputs": data}
        raise HostedModelAdapterError("Unexpected completion payload format")

    @staticmethod
    def _extract_error_text(payload: str) -> str:
        try:
            data = json.loads(payload)
        except ValueError:
            return payload
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, str) and error:
                return error
            return json.dumps(data)
        if isinstance(data, str):
            return data
        return json.dumps(data)

    @staticmethod
    def _parse_scores_html(html: str) -> dict[str, float]:
        """Parse the 14 condition scores from the HTML prediction output.

        Handles both "Condition: 0.85" text format and HTML table format
        with <td>Condition</td><td>0.85</td> cells. Returns raw scores
        without assuming calibrated probabilities.
        """
        scores: dict[str, float] = {}

        # Pattern 1: HTML table cells <td>Condition</td><td>0.85</td>
        cell_matches = re.finditer(
            r"<td[^>]*>\s*([A-Za-z][A-Za-z\s/&-]{2,40})\s*</td>\s*<td[^>]*>\s*(\d*\.?\d+)\s*</td>",
            html,
            re.IGNORECASE,
        )
        for match in cell_matches:
            label = match.group(1).strip()
            try:
                value = float(match.group(2))
            except ValueError:
                continue
            if 0.0 <= value <= 1.0:
                scores[label] = value

        # Pattern 2: "Condition: 0.85" or "Condition = 0.85" text format
        if not scores:
            for match in re.finditer(
                r"([A-Za-z][A-Za-z\s/&-]{2,40})\s*[:=]\s*(\d*\.?\d+)", html
            ):
                label = match.group(1).strip()
                try:
                    value = float(match.group(2))
                except ValueError:
                    continue
                if 0.0 <= value <= 1.0:
                    scores[label] = value

        return scores

    @staticmethod
    def _extract_heatmap_url(data: dict[str, Any]) -> str | None:
        """Extract the Grad-CAM heatmap URL from the result payload."""
        outputs = data.get("outputs", [])
        if not isinstance(outputs, list) or len(outputs) < 2:
            return None
        heatmap_data = outputs[1]
        if isinstance(heatmap_data, dict):
            return heatmap_data.get("url") or heatmap_data.get("path")
        return None

    @staticmethod
    def _extract_predicted_class(
        scores: dict[str, float], html: str
    ) -> str:
        """Determine the predicted class from the highest-scoring condition."""
        if scores:
            return max(scores, key=scores.get)
        # Fallback: try to find a predicted class label in the HTML.
        match = re.search(r"(?:Predicted|Prediction|Class)[:\s]+([A-Za-z][A-Za-z\s/&-]{2,40})", html)
        if match:
            return match.group(1).strip()
        return "unknown"

    async def infer(self, image_bytes: bytes, filename: str) -> HostedModelResult:
        """Run hosted inference on the provided image bytes."""
        try:
            file_path = await self._upload_image(image_bytes, filename)
            event_id = await self._call_predict(file_path)
            data = await self._poll_result(event_id, (file_path, filename))
        except HostedModelAdapterError:
            raise
        except Exception as exc:
            raise HostedModelAdapterError(
                f"Hosted model inference failed: {type(exc).__name__}"
            ) from exc

        outputs = data.get("outputs", [])
        scores_html = ""
        if isinstance(outputs, list) and len(outputs) > 0:
            first = outputs[0]
            if isinstance(first, str):
                scores_html = first
            elif isinstance(first, dict):
                scores_html = first.get("text", "") or first.get("html", "") or ""

        confidence_values = self._parse_scores_html(scores_html)
        predicted_class = self._extract_predicted_class(confidence_values, scores_html)
        confidence = confidence_values.get(predicted_class, 0.0)
        heatmap_url = self._extract_heatmap_url(data)

        return HostedModelResult(
            predicted_class=predicted_class,
            confidence=confidence,
            confidence_values=confidence_values,
            findings=f"Hosted model prediction: {predicted_class}",
            heatmap_url=heatmap_url,
            model_identifier="Samer17/chest-xray-multilabel-classifier",
            model_version="hosted",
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
        if not settings.HF_TOKEN:
            return None
        _adapter = HostedChestModelAdapter(
            base_url=settings.HOSTED_CHEST_MODEL_URL,
            endpoint=settings.HOSTED_CHEST_MODEL_ENDPOINT,
            timeout_seconds=settings.HOSTED_CHEST_MODEL_TIMEOUT_SECONDS,
            hf_token=settings.HF_TOKEN,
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
