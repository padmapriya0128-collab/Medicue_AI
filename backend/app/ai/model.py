import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.ai.errors import ModelUnavailableError
from app.core.config import settings


@dataclass(frozen=True)
class RegionModelConfig:
    """Configuration for a region-specific AI model."""

    region: str
    model_id: str
    model_version: str
    task: str
    weights_path: str | None
    gradcam_supported: bool = False


# Map scan category strings (from Scan.scan_category) to body regions.
# Only exact, known category strings are mapped. Ambiguous or unknown
# categories are intentionally left unmapped so the caller can return
# model_unavailable instead of guessing.
SCAN_CATEGORY_TO_REGION: dict[str, str] = {
    "chest-xray": "chest",
    "chest x-ray": "chest",
    "chest xray": "chest",
    "xr chest": "chest",
    "hand-xray": "hand",
    "hand x-ray": "hand",
    "hand xray": "hand",
    "wrist-xray": "wrist",
    "wrist x-ray": "wrist",
    "wrist xray": "wrist",
    "shoulder-xray": "shoulder",
    "shoulder x-ray": "shoulder",
    "shoulder xray": "shoulder",
    "elbow-xray": "elbow",
    "elbow x-ray": "elbow",
    "elbow xray": "elbow",
    "knee-xray": "knee",
    "knee x-ray": "knee",
    "knee xray": "knee",
    "spine-xray": "spine",
    "spine x-ray": "spine",
    "spine xray": "spine",
    "other-xray": "other",
    "other x-ray": "other",
    "other xray": "other",
}


# Region-specific model registry. Each region can have its own model
# configuration and weights path. All entries currently have no weights
# configured (weights_path=None), meaning every region reports
# model_unavailable until actual trained weights are provided.
REGION_MODEL_CONFIGS: dict[str, RegionModelConfig] = {
    "chest": RegionModelConfig(
        region="chest",
        model_id="chest-xray-v1",
        model_version="1.0.0",
        task="classification",
        weights_path=None,
        gradcam_supported=False,
    ),
    "hand": RegionModelConfig(
        region="hand",
        model_id="hand-xray-v1",
        model_version="1.0.0",
        task="classification",
        weights_path=None,
        gradcam_supported=False,
    ),
    "wrist": RegionModelConfig(
        region="wrist",
        model_id="wrist-xray-v1",
        model_version="1.0.0",
        task="classification",
        weights_path=None,
        gradcam_supported=False,
    ),
    "shoulder": RegionModelConfig(
        region="shoulder",
        model_id="shoulder-xray-v1",
        model_version="1.0.0",
        task="classification",
        weights_path=None,
        gradcam_supported=False,
    ),
    "elbow": RegionModelConfig(
        region="elbow",
        model_id="elbow-xray-v1",
        model_version="1.0.0",
        task="classification",
        weights_path=None,
        gradcam_supported=False,
    ),
    "knee": RegionModelConfig(
        region="knee",
        model_id="knee-xray-v1",
        model_version="1.0.0",
        task="classification",
        weights_path=None,
        gradcam_supported=False,
    ),
    "spine": RegionModelConfig(
        region="spine",
        model_id="spine-xray-v1",
        model_version="1.0.0",
        task="classification",
        weights_path=None,
        gradcam_supported=False,
    ),
    "other": RegionModelConfig(
        region="other",
        model_id="other-xray-v1",
        model_version="1.0.0",
        task="classification",
        weights_path=None,
        gradcam_supported=False,
    ),
}


class _TrainedModel:
    def __init__(self, identifier: str, version: str, predictor, labels: list[str]):
        self.identifier = identifier
        self.version = version
        self._predict = predictor
        self._labels = labels

    def predict(self, array: np.ndarray) -> tuple[str, float, dict[str, float]]:
        output = self._predict(array)
        values = self._probabilities(output)
        index = int(np.argmax(values))
        scores = {self._labels[i]: float(values[i]) for i in range(len(self._labels))}
        return self._labels[index], float(values[index]), scores

    @staticmethod
    def _probabilities(output) -> np.ndarray:
        values = np.asarray(output, dtype=np.float32).reshape(-1)
        if values.size == 0:
            raise ModelUnavailableError("Model returned an empty output.")
        if np.all(values >= 0) and abs(float(values.sum()) - 1.0) < 1e-3:
            return values
        shifted = values - float(values.max())
        exp = np.exp(shifted)
        return exp / exp.sum()


class ModelRegistry:
    """Multi-region model registry with lazy per-region loading.

    Each registered region has its own model configuration and weights path.
    Models are loaded on first use (lazy) and cached per region. No models
    are loaded into memory simultaneously at startup.
    """

    def __init__(self):
        self._models: dict[str, _TrainedModel | None] = {}
        self._errors: dict[str, str | None] = {}
        self._lock = threading.Lock()
        self._configs = REGION_MODEL_CONFIGS

    def get_config(self, region: str) -> RegionModelConfig | None:
        """Return the model configuration for a region, or None if unknown."""
        return self._configs.get(region)

    def list_regions(self) -> list[str]:
        """Return all registered region names."""
        return sorted(self._configs.keys())

    def has_model(self, region: str) -> bool:
        """Return True if a model configuration exists for the region."""
        return region in self._configs

    def load(self, region: str) -> _TrainedModel:
        """Load and return the model for the given region (lazy, cached)."""
        with self._lock:
            if self._models.get(region) is not None:
                return self._models[region]

            config = self._configs.get(region)
            if config is None:
                error = f"No model registered for region '{region}'."
                self._errors[region] = error
                raise ModelUnavailableError(error)

            weights_path = config.weights_path
            if not weights_path:
                error = (
                    f"No trained AI model weights are configured for region "
                    f"'{region}' ({config.model_id}). Set the region's weights "
                    f"path and model format before analysis."
                )
                self._errors[region] = error
                raise ModelUnavailableError(error)

            if self._errors.get(region) is not None:
                raise ModelUnavailableError(self._errors[region])

            path = Path(weights_path)
            if not path.exists():
                error = (
                    f"Model weights file not found for region '{region}': {weights_path}"
                )
                self._errors[region] = error
                raise ModelUnavailableError(error)

            labels = [
                label.strip()
                for label in settings.AI_CLASS_LABELS.split(",")
                if label.strip()
            ]
            if not labels:
                error = "AI class labels are not configured (AI_CLASS_LABELS is empty)."
                self._errors[region] = error
                raise ModelUnavailableError(error)

            image_format = settings.AI_MODEL_FORMAT.lower()
            try:
                if image_format == "onnx":
                    import onnxruntime as ort

                    session = ort.InferenceSession(
                        str(path), providers=["CPUExecutionProvider"]
                    )
                    input_name = session.get_inputs()[0].name
                    input_shape = session.get_inputs()[0].shape

                    def predict(array: np.ndarray):
                        feed = array.reshape(1, 1, *array.shape[:2])
                        if (
                            isinstance(input_shape, list)
                            and len(input_shape) == 4
                            and all(isinstance(dim, int) for dim in input_shape)
                            and feed.size == int(np.prod(input_shape))
                        ):
                            feed = feed.reshape(input_shape)
                        return session.run(None, {input_name: feed})[0]

                elif image_format == "torch":
                    import torch

                    checkpoint = torch.load(str(path), map_location="cpu")
                    model = (
                        checkpoint.get("model")
                        if isinstance(checkpoint, dict)
                        else checkpoint
                    )
                    model.eval()

                    def predict(array: np.ndarray):
                        tensor = torch.from_numpy(array).unsqueeze(0)
                        with torch.no_grad():
                            return model(tensor).detach().numpy()

                else:
                    raise ModelUnavailableError(
                        f"Unsupported AI model format: {image_format or 'not set'}."
                    )
            except ModelUnavailableError as exc:
                self._errors[region] = str(exc)
                raise
            except Exception as exc:
                error = (
                    f"AI model for region '{region}' could not be loaded: "
                    f"{type(exc).__name__}."
                )
                self._errors[region] = error
                raise ModelUnavailableError(error) from exc

            self._models[region] = _TrainedModel(
                identifier=config.model_id,
                version=config.model_version,
                predictor=predict,
                labels=labels,
            )
            return self._models[region]

    def is_gradcam_supported(self, region: str) -> bool:
        """Return True if Grad-CAM is supported for the region's model."""
        config = self._configs.get(region)
        return bool(config and config.gradcam_supported)


class _SingleModelAdapter:
    """Backward-compatible adapter wrapping the multi-region registry.

    Exposes the original `load()` / `_model` / `_error` interface used by
    existing callers that expect a single default model (chest region).
    """

    def __init__(self, registry: ModelRegistry):
        self._registry = registry
        self._model: _TrainedModel | None = None
        self._error: str | None = None
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            if self._error is not None:
                raise ModelUnavailableError(self._error)
            try:
                self._model = self._registry.load("chest")
            except ModelUnavailableError as exc:
                self._error = str(exc)
                raise
            return self._model


_registry = ModelRegistry()


def get_model_registry() -> ModelRegistry:
    """Return the multi-region model registry."""
    return _registry


def get_default_model() -> _SingleModelAdapter:
    """Return a backward-compatible single-model adapter (defaults to chest)."""
    return _SingleModelAdapter(_registry)


def reset_model_registry() -> None:
    global _registry
    _registry = ModelRegistry()