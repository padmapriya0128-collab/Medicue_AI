import io
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import select

from app.main import app
from app.models.user import AIAnalysis, Scan, User
from app.services.comparison import (
    COMPARISON_DISCLAIMER,
    TORCHXRAYVISION_PATHOLOGY_LABELS,
    AnalysisSnapshot,
    compare_analyses,
)

PATIENT_REGISTER = {
    "fullName": "Alice Patient",
    "email": "alice.cmp@example.com",
    "phone": "+1234567890",
    "password": "Password123",
    "confirmPassword": "Password123",
}


def _make_scores(default: float = 0.1, **overrides: float) -> dict[str, float]:
    scores = {label: default for label in TORCHXRAYVISION_PATHOLOGY_LABELS}
    scores.update(overrides)
    return scores


def _snapshot(
    *,
    analysis_id: str | None = None,
    scan_id: str | None = None,
    status: str = "completed",
    model_identifier: str | None = "torchxrayvision/densenet121-res224-all",
    model_version: str | None = "hosted-kaggle",
    scores: dict | None = None,
) -> AnalysisSnapshot:
    return AnalysisSnapshot(
        analysis_id=analysis_id or str(uuid.uuid4()),
        scan_id=scan_id or str(uuid.uuid4()),
        status=status,
        model_identifier=model_identifier,
        model_version=model_version,
        confidence_values=scores,
    )


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (120, 120, 120)).save(buf, format="PNG")
    return buf.getvalue()


# ---- Unit tests covering all classification & integrity rules ----


def test_finding_score_decreases_is_classified_improved():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(scan_id=s1, scores=_make_scores(Infiltration=0.80)),
        followup_analysis=_snapshot(scan_id=s2, scores=_make_scores(Infiltration=0.60)),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    assert result.comparison_status == "complete"
    assert len(result.all_pathologies) == 18
    improved = {i.label: i for i in result.improved_findings}
    assert "Infiltration" in improved
    assert improved["Infiltration"].score_difference == pytest.approx(-0.20)
    assert improved["Infiltration"].direction == "decreased"
    assert "not confirmed clinical recovery" in improved["Infiltration"].explanation.lower()


def test_finding_newly_detected_in_followup():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(scan_id=s1, scores=_make_scores(Pneumothorax=0.35)),
        followup_analysis=_snapshot(scan_id=s2, scores=_make_scores(Pneumothorax=0.62)),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    new_map = {i.label: i for i in result.new_findings}
    assert "Pneumothorax" in new_map
    assert new_map["Pneumothorax"].score_difference == pytest.approx(0.27)
    assert "does not confirm a newly developed disease" in new_map["Pneumothorax"].explanation.lower()
    assert new_map["Pneumothorax"].label not in {i.label for i in result.persistent_findings}


def test_finding_detected_in_both_with_increased_score():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(
            scan_id=s1,
            scores=_make_scores(Effusion=0.55, Cardiomegaly=0.52),
        ),
        followup_analysis=_snapshot(
            scan_id=s2,
            scores=_make_scores(Effusion=0.75, Cardiomegaly=0.55),
        ),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    persistent = {i.label: i for i in result.persistent_findings}
    worsened = {i.label: i for i in result.worsened_findings}
    assert persistent["Effusion"].direction == "increased"
    assert persistent["Cardiomegaly"].direction == "increased"
    # Effusion increased >= 0.05 -> also worsened
    assert "Effusion" in worsened
    assert worsened["Effusion"].score_difference == pytest.approx(0.20)
    assert "not confirmed disease progression" in worsened["Effusion"].explanation.lower()
    # Cardiomegaly increased 0.03 < 0.05 -> persistent only, not worsened
    assert "Cardiomegaly" not in worsened


def test_finding_detected_in_both_with_decreased_score():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(
            scan_id=s1,
            scores=_make_scores(Consolidation=0.70, Fibrosis=0.56),
        ),
        followup_analysis=_snapshot(
            scan_id=s2,
            scores=_make_scores(Consolidation=0.58, Fibrosis=0.53),
        ),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    persistent = {i.label: i for i in result.persistent_findings}
    improved = {i.label: i for i in result.improved_findings}
    assert persistent["Consolidation"].direction == "decreased"
    assert persistent["Fibrosis"].direction == "decreased"
    assert "Consolidation" in improved
    assert "Fibrosis" not in improved


def test_finding_no_longer_detected_in_followup():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(scan_id=s1, scores=_make_scores(Nodule=0.68)),
        followup_analysis=_snapshot(scan_id=s2, scores=_make_scores(Nodule=0.31)),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    nld = {i.label: i for i in result.no_longer_detected_findings}
    assert "Nodule" in nld
    assert "not indicate medical resolution" in nld["Nodule"].explanation.lower()
    assert nld["Nodule"].score_difference == pytest.approx(-0.37)


def test_no_meaningful_changes():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(scan_id=s1, scores=_make_scores(0.12, Emphysema=0.55)),
        followup_analysis=_snapshot(scan_id=s2, scores=_make_scores(0.13, Emphysema=0.57)),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    assert result.comparison_status == "complete"
    assert result.improved_findings == []
    assert result.new_findings == []
    assert result.worsened_findings == []
    assert result.no_longer_detected_findings == []
    assert len(result.persistent_findings) == 1
    assert "no meaningful model score changes" in result.comparison_summary.lower()


def test_missing_analysis_for_either_scan():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    r_missing_base = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=None,
        followup_analysis=_snapshot(scan_id=s2, scores=_make_scores()),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    assert r_missing_base.comparison_status == "insufficient_analysis"
    assert "baseline" in r_missing_base.status_message.lower()

    r_missing_fup = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(scan_id=s1, scores=_make_scores()),
        followup_analysis=_snapshot(scan_id=s2, status="model_unavailable", scores=None),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    assert r_missing_fup.comparison_status == "insufficient_analysis"
    assert "follow-up" in r_missing_fup.status_message.lower()


def test_missing_pathology_scores_never_treated_as_zero():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    base = _make_scores(0.2)
    fup = _make_scores(0.2)
    del base["Mass"]
    fup["Hernia"] = None  # type: ignore[assignment]
    fup["Fracture"] = float("nan")
    fup["Edema"] = "invalid"  # type: ignore[assignment]

    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(scan_id=s1, scores=base),
        followup_analysis=_snapshot(scan_id=s2, scores=fup),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    assert result.comparison_status == "partial"
    assert set(result.missing_pathologies) == {"Mass", "Hernia", "Fracture", "Edema"}
    by_label = {i.label: i for i in result.all_pathologies}
    for label in ("Mass", "Hernia", "Fracture", "Edema"):
        assert by_label[label].score_difference is None
        assert by_label[label].category == "unavailable"
        assert by_label[label].baseline_score != 0.0 or label != "Mass"
    assert by_label["Mass"].baseline_score is None
    assert by_label["Hernia"].followup_score is None


def test_different_scan_ids_identical_analysis_id_rejected():
    s1, s2, shared_aid = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(analysis_id=shared_aid, scan_id=s1, scores=_make_scores()),
        followup_analysis=_snapshot(analysis_id=shared_aid, scan_id=s2, scores=_make_scores()),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    assert result.comparison_status == "invalid_pair"
    assert "self-comparison" in result.status_message.lower()


def test_incompatible_model_versions_rejected():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(scan_id=s1, model_version="v1", scores=_make_scores()),
        followup_analysis=_snapshot(scan_id=s2, model_version="v2", scores=_make_scores()),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    assert result.comparison_status == "incompatible_models"
    assert "incompatible" in result.status_message.lower()


def test_all_18_pathology_labels_returned():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(scan_id=s1, scores=_make_scores()),
        followup_analysis=_snapshot(scan_id=s2, scores=_make_scores()),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    labels = [i.label for i in result.all_pathologies]
    assert len(labels) == 18
    assert labels == list(TORCHXRAYVISION_PATHOLOGY_LABELS)
    assert result.disclaimer == COMPARISON_DISCLAIMER


def test_mismatched_analysis_scan_id_rejected():
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    result = compare_analyses(
        baseline_scan_id=s1,
        followup_scan_id=s2,
        baseline_analysis=_snapshot(scan_id=s2, scores=_make_scores()),
        followup_analysis=_snapshot(scan_id=s2, scores=_make_scores()),
        detection_threshold=0.5,
        meaningful_change_threshold=0.05,
    )
    assert result.comparison_status == "invalid_pair"


# ---- Endpoint integration test ----


@pytest.mark.asyncio
async def test_compare_endpoint_returns_18_scores_and_preserves_scan_analysis_association(
    client: AsyncClient, db_session
):
    await client.post("/patient/auth/register", json=PATIENT_REGISTER)
    user = (
        await db_session.execute(select(User).where(User.email == PATIENT_REGISTER["email"]))
    ).scalar_one()

    scan1 = (
        await client.post(
            "/patient/scans/upload",
            files={"file": ("baseline.png", _png_bytes(), "image/png")},
            data={"scanCategory": "chest-xray"},
        )
    ).json()
    scan2 = (
        await client.post(
            "/patient/scans/upload",
            files={"file": ("followup.png", _png_bytes(), "image/png")},
            data={"scanCategory": "chest-xray"},
        )
    ).json()

    base_scores = _make_scores(0.1, Infiltration=0.72, Nodule=0.60, Effusion=0.55)
    fup_scores = _make_scores(0.1, Infiltration=0.55, Nodule=0.35, Effusion=0.75, Pneumothorax=0.58)

    a1 = AIAnalysis(
        scan_id=uuid.UUID(scan1["id"]),
        patient_id=user.id,
        model_identifier="torchxrayvision/densenet121-res224-all",
        model_version="hosted-kaggle",
        status="completed",
        predicted_class="Infiltration",
        confidence=0.72,
        confidence_values=base_scores,
    )
    a2 = AIAnalysis(
        scan_id=uuid.UUID(scan2["id"]),
        patient_id=user.id,
        model_identifier="torchxrayvision/densenet121-res224-all",
        model_version="hosted-kaggle",
        status="completed",
        predicted_class="Effusion",
        confidence=0.75,
        confidence_values=fup_scores,
    )
    db_session.add_all([a1, a2])
    await db_session.commit()

    # Same scan -> 400
    same_resp = await client.get(
        f"/patient/scans/compare?baselineId={scan1['id']}&followupId={scan1['id']}"
    )
    assert same_resp.status_code == 400

    resp = await client.get(
        f"/patient/scans/compare?baselineId={scan1['id']}&followupId={scan2['id']}"
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["comparisonStatus"] == "complete"
    assert body["previousScan"]["analysisId"] == str(a1.id)
    assert body["currentScan"]["analysisId"] == str(a2.id)
    assert body["previousScan"]["analysisId"] != body["currentScan"]["analysisId"]
    assert body["previousScan"]["dateLabel"] == "Upload date"
    assert body["imageComparison"]["performed"] is False
    assert body["disclaimer"] == COMPARISON_DISCLAIMER
    assert len(body["allPathologies"]) == 18

    assert "Infiltration" in {x["label"] for x in body["improvedFindings"]}
    assert "Nodule" in {x["label"] for x in body["noLongerDetectedFindings"]}
    assert "Pneumothorax" in {x["label"] for x in body["newFindings"]}
    assert "Effusion" in {x["label"] for x in body["worsenedFindings"]}
    assert {"Infiltration", "Effusion"}.issubset(
        {x["label"] for x in body["persistentFindings"]}
    )

    # Unauthenticated -> 401
    anonymous = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    async with anonymous:
        assert (
            await anonymous.get(
                f"/patient/scans/compare?baselineId={scan1['id']}&followupId={scan2['id']}"
            )
        ).status_code == 401
