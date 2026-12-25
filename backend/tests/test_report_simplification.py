import io
import json

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import select

from app.ai.llm import LLMError, LLMUnavailableError, get_llm_service
from app.api.v1.reports import _parse_simplification_output
from app.main import app
from app.models.user import AIAnalysis, GeneratedReport, MedicalReport, Scan, User
from app.services.comparison import TORCHXRAYVISION_PATHOLOGY_LABELS
from app.services.storage import get_storage

PATIENT_REGISTER = {
    "fullName": "Alice Patient",
    "email": "alice.simp@example.com",
    "phone": "+1234567890",
    "password": "Password123",
    "confirmPassword": "Password123",
}


class _FakeLLM:
    def __init__(self, response: str | None = None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.captured_messages: list[dict[str, str]] = []

    async def generate(self, messages: list[dict[str, str]], **kwargs) -> str:
        self.captured_messages = messages
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (100, 100, 100)).save(buf, format="PNG")
    return buf.getvalue()


def _fake_structured_response() -> str:
    return json.dumps(
        {
            "simplifiedOverview": "This report summarizes AI prediction scores from a chest X-ray.",
            "termBreakdowns": [
                {
                    "term": "Infiltration",
                    "simpleMeaning": "A denser area noticed on a chest X-ray image.",
                    "context": "The source report contains an AI prediction score for this finding.",
                }
            ],
            "findingsExplanation": "The AI model reported prediction scores for 18 labels. These are not confirmed diagnoses.",
            "importantObservations": ["Infiltration AI prediction score: 0.5121"],
            "doctorQuestions": [
                "What do these AI prediction scores mean in the context of my symptoms?"
            ],
        }
    )


# ---- Unit tests for JSON parsing and recovery ----


def test_parse_valid_json():
    parsed = _parse_simplification_output(_fake_structured_response())
    assert parsed["simplifiedOverview"] == "This report summarizes AI prediction scores from a chest X-ray."
    assert parsed["termBreakdowns"][0]["term"] == "Infiltration"
    assert parsed["termBreakdowns"][0]["simpleMeaning"]
    assert parsed["termBreakdowns"][0]["context"]
    assert parsed["findingsExplanation"]
    assert parsed["importantObservations"] == ["Infiltration AI prediction score: 0.5121"]
    assert len(parsed["doctorQuestions"]) == 1


def test_parse_json_wrapped_in_markdown_fences():
    raw = f"```json\n{_fake_structured_response()}\n```"
    parsed = _parse_simplification_output(raw)
    assert parsed["simplifiedOverview"].startswith("This report summarizes")
    assert len(parsed["termBreakdowns"]) == 1
    assert len(parsed["doctorQuestions"]) == 1


def test_parse_nested_json_inside_simplified_overview():
    inner = _fake_structured_response()
    outer = json.dumps({"simplifiedOverview": inner})
    parsed = _parse_simplification_output(outer)
    assert not parsed["simplifiedOverview"].lstrip().startswith("{")
    assert parsed["simplifiedOverview"].startswith("This report summarizes")
    assert parsed["termBreakdowns"][0]["term"] == "Infiltration"
    assert parsed["importantObservations"] == ["Infiltration AI prediction score: 0.5121"]
    assert len(parsed["doctorQuestions"]) == 1


def test_parse_escaped_quotes_and_surrounding_prose():
    payload = json.dumps(
        {
            "simplifiedOverview": 'The report mentions a "Mass" prediction score.',
            "termBreakdowns": [
                {
                    "term": "Mass",
                    "simpleMeaning": 'An area sometimes described as a "distinct shadow" on imaging.',
                    "context": "Listed with AI prediction score 0.6635.",
                }
            ],
            "findingsExplanation": 'Reported "Mass" score is 0.6635.',
            "importantObservations": ["Mass: 0.6635"],
            "doctorQuestions": ['What does "Mass" mean here?'],
        }
    )
    raw = f"Here is your simplified report:\n{payload}\nHope this helps."
    parsed = _parse_simplification_output(raw)
    assert '"Mass"' in parsed["simplifiedOverview"]
    assert parsed["termBreakdowns"][0]["term"] == "Mass"
    assert parsed["importantObservations"] == ["Mass: 0.6635"]
    assert parsed["doctorQuestions"] == ['What does "Mass" mean here?']


def test_parse_truncated_json_recovers_completed_fields_without_raw_json():
    truncated = (
        '{"simplifiedOverview": "An AI model analyzed a chest X-ray image.", '
        '"termBreakdowns": ['
        '{"term": "Mass", "simpleMeaning": "A distinct area on imaging.", "context": "Score: 0.6635"}, '
        '{"term": "Emphysema", "simpleMeaning": "Air sac changes'
    )
    parsed = _parse_simplification_output(truncated)
    assert parsed["simplifiedOverview"] == "An AI model analyzed a chest X-ray image."
    assert not parsed["simplifiedOverview"].lstrip().startswith("{")
    assert len(parsed["termBreakdowns"]) == 1
    assert parsed["termBreakdowns"][0]["term"] == "Mass"


def test_parse_completely_invalid_json_never_dumps_raw_json():
    raw = '{"simplifiedOverview": "broken json...'
    parsed = _parse_simplification_output(raw)
    assert not parsed["simplifiedOverview"].lstrip().startswith("{")
    assert "try clicking simplify report again" in parsed["simplifiedOverview"].lower()


def test_parse_legacy_llm_key_names_still_normalized():
    raw = json.dumps(
        {
            "simplifiedOverview": "Summary text.",
            "termBreakdowns": [
                {
                    "medicalTerm": "Edema",
                    "plainExplanation": "Extra fluid in lung tissue.",
                    "generalMeaning": "A general imaging term.",
                }
            ],
            "questionsForDoctor": ["Should I get a follow-up scan?"],
        }
    )
    parsed = _parse_simplification_output(raw)
    assert parsed["termBreakdowns"][0]["term"] == "Edema"
    assert parsed["termBreakdowns"][0]["simpleMeaning"] == "Extra fluid in lung tissue."
    assert parsed["termBreakdowns"][0]["context"] == "A general imaging term."
    assert parsed["doctorQuestions"] == ["Should I get a follow-up scan?"]


# ---- Endpoint integration tests ----


@pytest.mark.asyncio
async def test_simplify_generated_xray_pdf_extracts_actual_content_and_returns_6_sections(
    client: AsyncClient, db_session
):
    await client.post("/patient/auth/register", json=PATIENT_REGISTER)
    user = (
        await db_session.execute(select(User).where(User.email == PATIENT_REGISTER["email"]))
    ).scalar_one()

    scan_bytes = _png_bytes()
    scan_key = get_storage().save(scan_bytes, f"patients/{user.id}/scans", ".png")
    scan = Scan(
        patient_id=user.id,
        title="Chest Simplify Scan",
        scan_category="chest-xray",
        original_filename="simplify.png",
        storage_key=scan_key,
        file_format="png",
        mime_type="image/png",
        file_size_bytes=len(scan_bytes),
        width=224,
        height=224,
        processing_status="processed",
    )
    db_session.add(scan)
    await db_session.flush()

    scores = {label: 0.1 for label in TORCHXRAYVISION_PATHOLOGY_LABELS}
    scores["Infiltration"] = 0.5121
    analysis = AIAnalysis(
        scan_id=scan.id,
        patient_id=user.id,
        model_identifier="torchxrayvision/densenet121-res224-all",
        model_version="hosted-kaggle",
        status="completed",
        predicted_class="Infiltration",
        confidence=0.5121,
        confidence_values=scores,
    )
    db_session.add(analysis)
    await db_session.commit()

    gen_resp = await client.post(
        "/patient/reports/generate",
        json={"reportType": "xray_analysis", "sourceRecordId": str(scan.id)},
    )
    assert gen_resp.status_code == 201
    gen_report = gen_resp.json()

    fake_llm = _FakeLLM(response=_fake_structured_response())
    app.dependency_overrides[get_llm_service] = lambda: fake_llm
    try:
        resp = await client.post(
            "/patient/reports/simplify",
            json={"reportId": gen_report["id"]},
        )
    finally:
        app.dependency_overrides.pop(get_llm_service, None)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["reportId"] == gen_report["id"]
    assert body["reportTitle"] == gen_report["title"]
    assert body["reportSource"] == "generated_report"
    assert not body["simplifiedOverview"].lstrip().startswith("{")
    assert body["termBreakdowns"][0]["term"] == "Infiltration"
    assert body["termBreakdowns"][0]["simpleMeaning"]
    assert body["termBreakdowns"][0]["context"]
    assert body["findingsExplanation"]
    assert body["importantObservations"] == [
        "Scan 1: Highest AI prediction – Infiltration (0.5121)."
    ]
    assert len(body["scanSummaries"]) == 1
    assert body["scanSummaries"][0]["scanId"] == str(scan.id)
    assert body["scanSummaries"][0]["analysisId"] == str(analysis.id)
    assert len(body["doctorQuestions"]) == 1
    assert "educational" in body["disclaimer"].lower()

    user_prompt = fake_llm.captured_messages[-1]["content"]
    assert "0.5121" in user_prompt
    assert "Atelectasis" in user_prompt
    assert "Infiltration" in user_prompt

    rows = (
        await db_session.execute(
            select(GeneratedReport).where(GeneratedReport.patient_id == user.id)
        )
    ).scalars().all()
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_simplify_manual_text_and_legacy_medical_report(client: AsyncClient, db_session):
    await client.post("/patient/auth/register", json=PATIENT_REGISTER)
    user = (
        await db_session.execute(select(User).where(User.email == PATIENT_REGISTER["email"]))
    ).scalar_one()

    med_report = MedicalReport(
        patient_id=user.id,
        title="Legacy Doctor Report",
        source_type="doctor_verified",
        status="verified",
        summary="Mild cardiomegaly noted.",
        key_findings=["Cardiomegaly"],
    )
    db_session.add(med_report)
    await db_session.commit()

    fake_llm = _FakeLLM(response=_fake_structured_response())
    app.dependency_overrides[get_llm_service] = lambda: fake_llm
    try:
        r_manual = await client.post(
            "/patient/reports/simplify",
            json={"reportText": "Mild pleural effusion noted on chest radiograph."},
        )
        assert r_manual.status_code == 200
        assert r_manual.json()["reportSource"] == "manual_text"
        assert "pleural effusion" in fake_llm.captured_messages[-1]["content"].lower()

        r_legacy = await client.post(
            "/patient/reports/simplify",
            json={"reportId": str(med_report.id)},
        )
        assert r_legacy.status_code == 200
        assert r_legacy.json()["reportSource"] == "medical_report"
        assert r_legacy.json()["reportTitle"] == "Legacy Doctor Report"
    finally:
        app.dependency_overrides.pop(get_llm_service, None)


@pytest.mark.asyncio
async def test_simplify_ownership_and_llm_error_handling(client: AsyncClient):
    await client.post("/patient/auth/register", json=PATIENT_REGISTER)
    gen_report = (
        await client.post(
            "/patient/reports/generate",
            json={"reportType": "patient_summary", "title": "Private Summary"},
        )
    ).json()

    anonymous = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    async with anonymous:
        assert (
            await anonymous.post(
                "/patient/reports/simplify",
                json={"reportId": gen_report["id"]},
            )
        ).status_code == 401

    app.dependency_overrides[get_llm_service] = lambda: _FakeLLM(
        error=LLMUnavailableError("not configured")
    )
    try:
        assert (
            await client.post(
                "/patient/reports/simplify",
                json={"reportId": gen_report["id"]},
            )
        ).status_code == 503
    finally:
        app.dependency_overrides.pop(get_llm_service, None)

    app.dependency_overrides[get_llm_service] = lambda: _FakeLLM(error=LLMError("boom"))
    try:
        assert (
            await client.post(
                "/patient/reports/simplify",
                json={"reportId": gen_report["id"]},
            )
        ).status_code == 502
    finally:
        app.dependency_overrides.pop(get_llm_service, None)

    await client.post(
        "/patient/auth/register",
        json={
            **PATIENT_REGISTER,
            "fullName": "Bob Other",
            "email": "bob.simp@example.com",
            "password": "BobPass123",
            "confirmPassword": "BobPass123",
        },
    )
    fake_llm = _FakeLLM(response=_fake_structured_response())
    app.dependency_overrides[get_llm_service] = lambda: fake_llm
    try:
        assert (
            await client.post(
                "/patient/reports/simplify",
                json={"reportId": gen_report["id"]},
            )
        ).status_code == 404
    finally:
        app.dependency_overrides.pop(get_llm_service, None)


@pytest.mark.asyncio
async def test_simplify_three_scan_report_groups_correctly_and_hides_technical_metadata(
    client: AsyncClient, db_session
):
    await client.post("/patient/auth/register", json=PATIENT_REGISTER)
    user = (
        await db_session.execute(select(User).where(User.email == PATIENT_REGISTER["email"]))
    ).scalar_one()

    storage = get_storage()
    scan_bytes = _png_bytes()

    scan_specs = [
        ("Scan A", "Mass", 0.6635, {"Mass": 0.6635, "Emphysema": 0.21}),
        ("Scan B", "Mass", 0.6635, {"Mass": 0.6635, "Emphysema": 0.25}),
        ("Scan C", "Emphysema", 0.5003, {"Emphysema": 0.5003, "Mass": None}),
    ]
    scans = []
    analyses = []
    for title, top_label, top_score, overrides in scan_specs:
        key = storage.save(scan_bytes, f"patients/{user.id}/scans", ".png")
        scan = Scan(
            patient_id=user.id,
            title=title,
            scan_category="chest-xray",
            original_filename=f"{title.lower().replace(' ', '_')}.png",
            storage_key=key,
            file_format="png",
            mime_type="image/png",
            file_size_bytes=len(scan_bytes),
            processing_status="processed",
        )
        db_session.add(scan)
        await db_session.flush()

        scores = {label: 0.05 for label in TORCHXRAYVISION_PATHOLOGY_LABELS}
        for k, v in overrides.items():
            if v is None:
                del scores[k]
            else:
                scores[k] = v

        analysis = AIAnalysis(
            scan_id=scan.id,
            patient_id=user.id,
            model_identifier="torchxrayvision/densenet121-res224-all",
            model_version="hosted-kaggle",
            status="completed",
            predicted_class=top_label,
            confidence=top_score,
            confidence_values=scores,
            heatmap_storage_key=None,
        )
        db_session.add(analysis)
        await db_session.flush()
        scans.append(scan)
        analyses.append(analysis)

    await db_session.commit()

    # Generate multi-scan X-ray report (no single sourceRecordId)
    gen_resp = await client.post(
        "/patient/reports/generate",
        json={"reportType": "xray_analysis"},
    )
    assert gen_resp.status_code == 201, gen_resp.text
    gen_report = gen_resp.json()
    assert gen_report["analysisId"] is None

    # Fake LLM returns noisy technical metadata inside importantObservations
    noisy_response = json.dumps(
        {
            "simplifiedOverview": "This report covers three chest X-ray analyses.",
            "termBreakdowns": [
                {
                    "term": "Mass",
                    "simpleMeaning": "A distinct area seen on imaging.",
                    "context": "Reported as an AI prediction score.",
                },
                {
                    "term": "Emphysema",
                    "simpleMeaning": "Changes affecting air sacs in the lungs.",
                    "context": "Reported as an AI prediction score.",
                },
            ],
            "findingsExplanation": "Two scans had Mass as highest AI score and one had Emphysema.",
            "importantObservations": [
                f"Scan ID: {scans[0].id}",
                f"Analysis ID: {analyses[0].id}",
                "Model: torchxrayvision/densenet121-res224-all (hosted-kaggle)",
                "Grad-CAM Available: no",
            ],
            "doctorQuestions": ["What do these three scan prediction scores mean together?"],
        }
    )

    fake_llm = _FakeLLM(response=noisy_response)
    app.dependency_overrides[get_llm_service] = lambda: fake_llm
    try:
        resp = await client.post(
            "/patient/reports/simplify",
            json={"reportId": gen_report["id"]},
        )
    finally:
        app.dependency_overrides.pop(get_llm_service, None)

    assert resp.status_code == 200, resp.text
    body = resp.json()

    # All 3 scans returned separately (duplicate top labels NOT merged)
    summaries = body["scanSummaries"]
    assert len(summaries) == 3

    expected_pairs = {(str(s.id), str(a.id)) for s, a in zip(scans, analyses)}
    actual_pairs = {(x["scanId"], x["analysisId"]) for x in summaries}
    assert actual_pairs == expected_pairs

    # Verify technical details preserved in scanSummaries
    for x in summaries:
        assert x["modelIdentifier"] == "torchxrayvision/densenet121-res224-all"
        assert x["modelVersion"] == "hosted-kaggle"
        assert x["gradCamAvailable"] is False
        assert x["analyzedAt"] is not None
        assert len(x["scores"]) == 18

    # Missing score on Scan C preserved as None (never converted to 0.0)
    scan_c_summary = next(x for x in summaries if x["scanId"] == str(scans[2].id))
    assert scan_c_summary["scores"]["Mass"] is None
    assert scan_c_summary["highestLabel"] == "Emphysema"
    assert scan_c_summary["highestScore"] == pytest.approx(0.5003)

    # Patient-facing importantObservations are clean (no UUIDs, model IDs, or Grad-CAM)
    obs = body["importantObservations"]
    assert len(obs) == 3
    joined_obs = " ".join(obs).lower()
    assert "mass (0.6635)" in joined_obs
    assert "emphysema (0.5003)" in joined_obs
    assert "grad-cam" not in joined_obs
    assert "densenet" not in joined_obs
    assert str(scans[0].id) not in joined_obs
    assert str(analyses[0].id) not in joined_obs
    assert "predictions" in body["disclaimer"].lower()