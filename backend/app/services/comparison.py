"""Deterministic TorchXRayVision 18-pathology follow-up comparison service.

Compares stored AI analysis results from two distinct chest X-ray scans
belonging to the same patient. Uses only actual stored inference scores—never
fabricates or substitutes missing values with zero, and never uses an LLM to
compute scores.

Threshold rationale:
- TorchXRayVision ``densenet121-res224-all`` outputs calibrated pathology
  probabilities in ``[0.0, 1.0]`` centered around a ``0.5`` operating point.
- ``detection_threshold`` (default ``0.5``) separates scores considered
  detected by the model from scores below detection.
- ``meaningful_change_threshold`` (default ``0.05``) filters minor
  floating-point or noise fluctuations when flagging decreased (improved) or
  increased (potentially worsened) prediction scores.
Both thresholds are configurable via ``COMPARISON_DETECTION_THRESHOLD`` and
``COMPARISON_MEANINGFUL_CHANGE_THRESHOLD`` environment settings.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping

TORCHXRAYVISION_PATHOLOGY_LABELS: tuple[str, ...] = (
    "Atelectasis",
    "Consolidation",
    "Infiltration",
    "Pneumothorax",
    "Edema",
    "Emphysema",
    "Fibrosis",
    "Effusion",
    "Pneumonia",
    "Pleural_Thickening",
    "Cardiomegaly",
    "Nodule",
    "Mass",
    "Hernia",
    "Lung Lesion",
    "Fracture",
    "Lung Opacity",
    "Enlarged Cardiomediastinum",
)

COMPARISON_DISCLAIMER = (
    "AI-generated comparison for research and informational purposes only. "
    "Changes in model prediction scores do not establish clinical improvement, "
    "disease progression, or diagnosis. All findings must be reviewed by a "
    "qualified radiologist or healthcare professional."
)

IMAGE_COMPARISON_REASON = (
    "Automated pixel-level image registration and alignment are not performed "
    "because differences in patient positioning, inspiration depth, exposure, "
    "and cropping can produce misleading artifacts. Only AI prediction scores "
    "were quantitatively compared. Use the side-by-side viewer for visual "
    "inspection."
)


def _parse_valid_score(value: Any) -> float | None:
    """Return a finite float score, or None if missing/null/invalid.

    Never converts missing or invalid values to 0.0.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric):
        return None
    return numeric


@dataclass(frozen=True)
class PathologyComparisonItem:
    label: str
    baseline_score: float | None
    followup_score: float | None
    score_difference: float | None
    baseline_detected: bool | None
    followup_detected: bool | None
    direction: str  # "increased" | "decreased" | "unchanged" | "unavailable"
    meaningful_change: bool
    category: str  # "improved" | "new" | "persistent" | "worsened" | "no_longer_detected" | "not_detected" | "unavailable"
    explanation: str


@dataclass(frozen=True)
class AnalysisSnapshot:
    analysis_id: str
    scan_id: str
    status: str
    model_identifier: str | None
    model_version: str | None
    confidence_values: Mapping[str, Any] | None


@dataclass(frozen=True)
class StructuredComparisonOutput:
    comparison_status: str  # "complete" | "partial" | "insufficient_analysis" | "incompatible_models" | "invalid_pair"
    status_message: str
    comparison_summary: str
    detection_threshold: float
    meaningful_change_threshold: float
    model_identifier: str | None
    model_version: str | None
    image_comparison_performed: bool
    image_comparison_reason: str
    disclaimer: str
    all_pathologies: list[PathologyComparisonItem] = field(default_factory=list)
    improved_findings: list[PathologyComparisonItem] = field(default_factory=list)
    new_findings: list[PathologyComparisonItem] = field(default_factory=list)
    persistent_findings: list[PathologyComparisonItem] = field(default_factory=list)
    worsened_findings: list[PathologyComparisonItem] = field(default_factory=list)
    no_longer_detected_findings: list[PathologyComparisonItem] = field(default_factory=list)
    missing_pathologies: list[str] = field(default_factory=list)


def _direction_label(diff: float) -> str:
    if diff > 1e-9:
        return "increased"
    if diff < -1e-9:
        return "decreased"
    return "unchanged"


def _empty_unavailable_items(
    baseline_scores: Mapping[str, Any] | None,
    followup_scores: Mapping[str, Any] | None,
    reason: str,
) -> list[PathologyComparisonItem]:
    items: list[PathologyComparisonItem] = []
    for label in TORCHXRAYVISION_PATHOLOGY_LABELS:
        b = _parse_valid_score(baseline_scores.get(label)) if isinstance(baseline_scores, Mapping) else None
        f = _parse_valid_score(followup_scores.get(label)) if isinstance(followup_scores, Mapping) else None
        items.append(
            PathologyComparisonItem(
                label=label,
                baseline_score=b,
                followup_score=f,
                score_difference=None,
                baseline_detected=None,
                followup_detected=None,
                direction="unavailable",
                meaningful_change=False,
                category="unavailable",
                explanation=reason,
            )
        )
    return items


def compare_analyses(
    *,
    baseline_scan_id: str,
    followup_scan_id: str,
    baseline_analysis: AnalysisSnapshot | None,
    followup_analysis: AnalysisSnapshot | None,
    detection_threshold: float,
    meaningful_change_threshold: float,
) -> StructuredComparisonOutput:
    """Compare two stored AI analyses using all 18 TorchXRayVision labels."""

    def _base(
        status: str,
        status_message: str,
        summary: str,
        model_id: str | None = None,
        model_ver: str | None = None,
        items: list[PathologyComparisonItem] | None = None,
        missing: list[str] | None = None,
    ) -> StructuredComparisonOutput:
        return StructuredComparisonOutput(
            comparison_status=status,
            status_message=status_message,
            comparison_summary=summary,
            detection_threshold=detection_threshold,
            meaningful_change_threshold=meaningful_change_threshold,
            model_identifier=model_id,
            model_version=model_ver,
            image_comparison_performed=False,
            image_comparison_reason=IMAGE_COMPARISON_REASON,
            disclaimer=COMPARISON_DISCLAIMER,
            all_pathologies=items or [],
            missing_pathologies=missing or [],
        )

    # Guard against comparing the same scan ID
    if baseline_scan_id == followup_scan_id:
        msg = "Baseline and follow-up scans must have different scan IDs."
        return _base("invalid_pair", msg, msg)

    # Verify each scan has a completed analysis record
    if baseline_analysis is None or baseline_analysis.status != "completed":
        msg = "Completed AI analysis is unavailable for the baseline scan."
        if followup_analysis is None or followup_analysis.status != "completed":
            msg = "Completed AI analysis is unavailable for both selected scans."
        return _base(
            "insufficient_analysis",
            msg,
            msg,
            items=_empty_unavailable_items(
                baseline_analysis.confidence_values if baseline_analysis else None,
                followup_analysis.confidence_values if followup_analysis else None,
                "Comparison unavailable because completed analysis is missing.",
            ),
            missing=list(TORCHXRAYVISION_PATHOLOGY_LABELS),
        )

    if followup_analysis is None or followup_analysis.status != "completed":
        msg = "Completed AI analysis is unavailable for the follow-up scan."
        return _base(
            "insufficient_analysis",
            msg,
            msg,
            items=_empty_unavailable_items(
                baseline_analysis.confidence_values,
                followup_analysis.confidence_values if followup_analysis else None,
                "Comparison unavailable because completed analysis is missing.",
            ),
            missing=list(TORCHXRAYVISION_PATHOLOGY_LABELS),
        )

    # Verify strict scan <-> analysis ownership and prevent self-comparison
    if baseline_analysis.scan_id != baseline_scan_id or followup_analysis.scan_id != followup_scan_id:
        msg = "Analysis record does not match its corresponding scan ID. Comparison aborted."
        return _base("invalid_pair", msg, msg)

    if baseline_analysis.analysis_id == followup_analysis.analysis_id:
        msg = "Both scans resolved to the same analysis record. Self-comparison is not allowed."
        return _base("invalid_pair", msg, msg)

    # Verify model compatibility
    base_model_id = (baseline_analysis.model_identifier or "").strip() or None
    fup_model_id = (followup_analysis.model_identifier or "").strip() or None
    base_model_ver = (baseline_analysis.model_version or "").strip() or None
    fup_model_ver = (followup_analysis.model_version or "").strip() or None

    if base_model_id != fup_model_id or base_model_ver != fup_model_ver:
        msg = (
            f"Model versions are incompatible for direct score comparison "
            f"(baseline: {base_model_id or 'unknown'} v{base_model_ver or 'unknown'}, "
            f"follow-up: {fup_model_id or 'unknown'} v{fup_model_ver or 'unknown'})."
        )
        return _base(
            "incompatible_models",
            msg,
            msg,
            items=_empty_unavailable_items(
                baseline_analysis.confidence_values,
                followup_analysis.confidence_values,
                "Scores are not directly comparable across different model versions.",
            ),
            missing=list(TORCHXRAYVISION_PATHOLOGY_LABELS),
        )

    base_scores = baseline_analysis.confidence_values
    fup_scores = followup_analysis.confidence_values
    if not isinstance(base_scores, Mapping) or not isinstance(fup_scores, Mapping):
        msg = "Stored pathology score maps are missing or have an incompatible format."
        return _base(
            "insufficient_analysis",
            msg,
            msg,
            model_id=base_model_id,
            model_ver=base_model_ver,
            items=_empty_unavailable_items(
                base_scores if isinstance(base_scores, Mapping) else None,
                fup_scores if isinstance(fup_scores, Mapping) else None,
                "Score format unavailable for comparison.",
            ),
            missing=list(TORCHXRAYVISION_PATHOLOGY_LABELS),
        )

    all_items: list[PathologyComparisonItem] = []
    improved: list[PathologyComparisonItem] = []
    new_findings: list[PathologyComparisonItem] = []
    persistent: list[PathologyComparisonItem] = []
    worsened: list[PathologyComparisonItem] = []
    no_longer_detected: list[PathologyComparisonItem] = []
    missing_labels: list[str] = []

    for label in TORCHXRAYVISION_PATHOLOGY_LABELS:
        b = _parse_valid_score(base_scores.get(label))
        f = _parse_valid_score(fup_scores.get(label))

        if b is None or f is None:
            missing_labels.append(label)
            reason = "Baseline score is missing or invalid." if b is None else "Follow-up score is missing or invalid."
            if b is None and f is None:
                reason = "Scores are missing or invalid in both scans."
            item = PathologyComparisonItem(
                label=label,
                baseline_score=b,
                followup_score=f,
                score_difference=None,
                baseline_detected=b >= detection_threshold if b is not None else None,
                followup_detected=f >= detection_threshold if f is not None else None,
                direction="unavailable",
                meaningful_change=False,
                category="unavailable",
                explanation=reason,
            )
            all_items.append(item)
            continue

        diff = round(f - b, 6)
        b_det = b >= detection_threshold
        f_det = f >= detection_threshold
        direction = _direction_label(diff)
        meaningful = abs(diff) >= meaningful_change_threshold

        if not b_det and f_det:
            category = "new"
            explanation = (
                "Newly detected by the AI model (moved from below to at/above the "
                "detection threshold). Does not confirm a newly developed disease."
            )
            item = PathologyComparisonItem(
                label=label,
                baseline_score=b,
                followup_score=f,
                score_difference=diff,
                baseline_detected=b_det,
                followup_detected=f_det,
                direction=direction,
                meaningful_change=meaningful,
                category=category,
                explanation=explanation,
            )
            new_findings.append(item)
        elif b_det and not f_det:
            category = "no_longer_detected"
            explanation = (
                "No longer detected by the AI model (dropped below the detection "
                "threshold). Does not indicate medical resolution or recovery."
            )
            item = PathologyComparisonItem(
                label=label,
                baseline_score=b,
                followup_score=f,
                score_difference=diff,
                baseline_detected=b_det,
                followup_detected=f_det,
                direction=direction,
                meaningful_change=meaningful,
                category=category,
                explanation=explanation,
            )
            no_longer_detected.append(item)
            if diff <= -meaningful_change_threshold:
                improved.append(item)
        elif b_det and f_det:
            if diff >= meaningful_change_threshold:
                category = "worsened"
                explanation = (
                    "Detected in both scans with a meaningful increase in model "
                    "prediction score. Indicates an increased prediction score, "
                    "not confirmed disease progression."
                )
            elif diff <= -meaningful_change_threshold:
                category = "improved"
                explanation = (
                    "Detected in both scans with a meaningful decrease in model "
                    "prediction score. Represents a decrease in model score, not "
                    "confirmed clinical recovery."
                )
            else:
                category = "persistent"
                explanation = (
                    f"Detected in both scans with score {direction} within the "
                    "configured meaningful-change threshold."
                )
            item = PathologyComparisonItem(
                label=label,
                baseline_score=b,
                followup_score=f,
                score_difference=diff,
                baseline_detected=b_det,
                followup_detected=f_det,
                direction=direction,
                meaningful_change=meaningful,
                category=category,
                explanation=explanation,
            )
            persistent.append(item)
            if diff >= meaningful_change_threshold:
                worsened.append(item)
            elif diff <= -meaningful_change_threshold:
                improved.append(item)
        else:
            category = "not_detected"
            explanation = "Below the configured detection threshold in both scans."
            item = PathologyComparisonItem(
                label=label,
                baseline_score=b,
                followup_score=f,
                score_difference=diff,
                baseline_detected=b_det,
                followup_detected=f_det,
                direction=direction,
                meaningful_change=meaningful,
                category=category,
                explanation=explanation,
            )

        all_items.append(item)

    if len(missing_labels) == len(TORCHXRAYVISION_PATHOLOGY_LABELS):
        status = "insufficient_analysis"
        status_message = "None of the 18 expected pathology scores were available for comparison."
    elif missing_labels:
        status = "partial"
        status_message = (
            f"Compared {len(TORCHXRAYVISION_PATHOLOGY_LABELS) - len(missing_labels)} of "
            f"{len(TORCHXRAYVISION_PATHOLOGY_LABELS)} pathology scores; "
            f"{len(missing_labels)} missing or invalid score(s) were excluded (never treated as zero)."
        )
    else:
        status = "complete"
        status_message = "All 18 pathology scores were compared using matching model versions."

    has_meaningful = bool(improved or new_findings or worsened or no_longer_detected)
    if status == "insufficient_analysis":
        summary = status_message
    elif not has_meaningful:
        summary = (
            "No meaningful model score changes were detected across comparable "
            "pathologies using the configured thresholds "
            f"(detection ≥ {detection_threshold:.2f}, meaningful change ≥ {meaningful_change_threshold:.2f})."
        )
    else:
        parts = []
        if improved:
            parts.append(f"{len(improved)} decreased-score (improved) finding(s)")
        if new_findings:
            parts.append(f"{len(new_findings)} newly detected finding(s)")
        if worsened:
            parts.append(f"{len(worsened)} increased-score (potentially worsened) finding(s)")
        if no_longer_detected:
            parts.append(f"{len(no_longer_detected)} no-longer-detected finding(s)")
        if persistent:
            parts.append(f"{len(persistent)} persistent finding(s)")
        summary = (
            "AI score comparison summary: "
            + ", ".join(parts)
            + ". Model score changes do not establish clinical improvement or progression."
        )

    return StructuredComparisonOutput(
        comparison_status=status,
        status_message=status_message,
        comparison_summary=summary,
        detection_threshold=detection_threshold,
        meaningful_change_threshold=meaningful_change_threshold,
        model_identifier=base_model_id,
        model_version=base_model_ver,
        image_comparison_performed=False,
        image_comparison_reason=IMAGE_COMPARISON_REASON,
        disclaimer=COMPARISON_DISCLAIMER,
        all_pathologies=all_items,
        improved_findings=improved,
        new_findings=new_findings,
        persistent_findings=persistent,
        worsened_findings=worsened,
        no_longer_detected_findings=no_longer_detected,
        missing_pathologies=missing_labels,
    )
