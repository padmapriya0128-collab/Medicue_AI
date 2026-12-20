"""Body-region identification service for MediCue AI X-ray analysis.

Resolves a scan's body region from its explicitly supplied scan category.
No trained classifier weights currently exist, so automatic identification
returns ``classifier_unavailable`` instead of inventing a prediction.

The interface is designed so a future trained body-region classifier can be
plugged in without changing callers.
"""

from dataclasses import dataclass
from typing import Optional

from app.ai.model import SCAN_CATEGORY_TO_REGION, get_model_registry


@dataclass(frozen=True)
class IdentificationResult:
    """Result of body-region identification."""

    region: Optional[str]
    source: Optional[str]  # "provided_category" or "classifier"
    status: str  # "provided_category", "classifier_unavailable", "unidentified"
    message: Optional[str]


def identify_region_from_category(
    scan_category: Optional[str],
) -> IdentificationResult:
    """Resolve body region from an explicitly supplied scan category.

    Returns ``provided_category`` when the category maps unambiguously to a
    registered region. Returns ``unidentified`` for missing, unknown, or
    ambiguous categories. Never infers from filenames or clinical notes.
    """
    if not scan_category or not scan_category.strip():
        return IdentificationResult(
            region=None,
            source=None,
            status="unidentified",
            message="No scan category supplied; body region could not be identified.",
        )

    category = scan_category.strip().lower()
    region = SCAN_CATEGORY_TO_REGION.get(category)

    if region is None:
        return IdentificationResult(
            region=None,
            source=None,
            status="unidentified",
            message=(
                f"Scan category '{scan_category.strip()}' does not map to a "
                f"registered body region; body region could not be identified."
            ),
        )

    return IdentificationResult(
        region=region,
        source="provided_category",
        status="provided_category",
        message=(
            f"Body region '{region}' identified from supplied scan category "
            f"'{scan_category.strip()}'."
        ),
    )


def identify_region_automatically(scan_bytes: bytes) -> IdentificationResult:
    """Automatically identify body region using a trained classifier.

    No trained classifier weights currently exist. This returns
    ``classifier_unavailable`` instead of fabricating a prediction or
    confidence score. A future trained classifier can be integrated here.
    """
    return IdentificationResult(
        region=None,
        source=None,
        status="classifier_unavailable",
        message=(
            "Automatic body-region identification is unavailable: no trained "
            "classifier weights are configured. Supply a scan category to "
            "identify the region explicitly."
        ),
    )


def resolve_region_for_analysis(
    scan_category: Optional[str],
) -> IdentificationResult:
    """Resolve the body region to use for analysis.

    Prefers an explicitly supplied scan category (``provided_category``).
    If the category is missing, unknown, or ambiguous, returns
    ``unidentified`` without falling through to the automatic classifier.
    The automatic classifier path is reserved for explicit calls and
    currently returns ``classifier_unavailable`` because no trained
    classifier weights exist.
    """
    result = identify_region_from_category(scan_category)
    if result.status == "provided_category":
        return result

    # Missing/unknown/ambiguous category: remain unidentified.
    # Do not fall through to the classifier to avoid guessing.
    return result


def region_has_configured_model(region: str) -> bool:
    """Return True if a model is registered and has weights for the region."""
    registry = get_model_registry()
    config = registry.get_config(region)
    if config is None:
        return False
    return bool(config.weights_path)
