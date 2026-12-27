import inspect
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_role
from app.ai.llm import LLMError, LLMUnavailableError, LLMService, get_llm_service
from app.ai.prompt import build_simplification_messages
from app.api.v1.medical_records import (
    _doctor_can_access_patient,
    _get_patient_or_404,
    _parse_key_findings,
)
from app.core.config import settings
from app.core.database import get_db
from app.models.user import (
    AIAnalysis,
    Appointment,
    Case,
    GeneratedReport,
    MedicalDocument,
    MedicalRecord,
    MedicalReport,
    OcrResult,
    Scan,
    User,
)
from app.schemas.auth import (
    ErrorResponse,
    GeneratedReportResponse,
    ReportGenerateRequest,
    SimplificationResult,
    SimplifyReportRequest,
)
from app.services.comparison import TORCHXRAYVISION_PATHOLOGY_LABELS
from app.services.pdf_report import build_pdf, MEDICAL_DISCLAIMER
from app.services.storage import get_storage, StorageError

router = APIRouter()

REPORT_TYPES = (
    "patient_summary",
    "medical_records",
    "case_review",
    "xray_analysis",
    "ocr_document",
)


def _report_to_response(report: GeneratedReport, prefix: str = "/patient") -> GeneratedReportResponse:
    return GeneratedReportResponse(
        id=str(report.id),
        reportType=report.report_type,
        title=report.title,
        sourceRecordType=report.source_record_type,
        sourceRecordId=str(report.source_record_id) if report.source_record_id else None,
        documentId=str(report.document_id) if report.document_id else None,
        analysisId=str(report.analysis_id) if report.analysis_id else None,
        fileSizeBytes=report.file_size_bytes,
        pageCount=report.page_count,
        generationStatus=report.generation_status,
        generatedAt=report.created_at.isoformat(),
        errorMessage=report.error_message,
        downloadUrl=f"{prefix}/reports/{report.id}/download",
    )


async def _report_or_404(
    db: AsyncSession, report_id: UUID, patient_id: UUID
) -> GeneratedReport:
    result = await db.execute(
        select(GeneratedReport).where(
            GeneratedReport.id == report_id,
            GeneratedReport.patient_id == patient_id,
        )
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    return report


async def _doctor_report_or_404(
    db: AsyncSession, report_id: UUID, doctor_id: UUID
) -> GeneratedReport:
    result = await db.execute(select(GeneratedReport).where(GeneratedReport.id == report_id))
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    if not await _doctor_can_access_patient(db, doctor_id, report.patient_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this report.",
        )
    return report


def _report_storage_bytes(report: GeneratedReport) -> bytes:
    try:
        return get_storage().read(report.storage_key)
    except (FileNotFoundError, StorageError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report file is unavailable.",
        ) from exc


async def _generate_patient_summary(
    db: AsyncSession, patient: User, source_record_id: Optional[UUID] = None
) -> tuple[str, list[tuple[str, list[str]]], Optional[str]]:
    sections = []
    extra = None
    rows = [f"Full Name: {patient.full_name}", f"Patient ID: {patient.id}", f"Role: {patient.role}"]
    sections.append(("Patient Profile", rows))

    result = await db.execute(
        select(MedicalRecord).where(MedicalRecord.patient_id == patient.id).order_by(MedicalRecord.recorded_at.desc()).limit(10)
    )
    records = result.scalars().all()
    if records:
        rows = [
            f"{r.record_type.title()} - {r.title} ({r.recorded_at.isoformat() if r.recorded_at else 'n/a'})"
            for r in records
        ]
        sections.append(("Recent Medical Records", rows))
    else:
        sections.append(("Recent Medical Records", ["No medical records on file."]))

    return f"Patient Medical Summary - {patient.full_name}", sections, extra


async def _generate_medical_records_report(
    db: AsyncSession, patient: User, source_record_id: Optional[UUID] = None
) -> tuple[str, list[tuple[str, list[str]]], Optional[str]]:
    sections = []
    result = await db.execute(
        select(MedicalRecord).where(MedicalRecord.patient_id == patient.id).order_by(MedicalRecord.recorded_at.desc())
    )
    records = result.scalars().all()
    if not records:
        sections.append(("Medical Records", ["No medical records on file."]))
        return f"Medical Records - {patient.full_name}", sections, None

    rows = []
    for r in records:
        rows.append(
            f"Type: {r.record_type}\nTitle: {r.title}\nRecorded: {r.recorded_at.isoformat() if r.recorded_at else 'n/a'}\nDoctor: {r.doctor_id or 'n/a'}\n{r.description}"
        )
    sections.append(("Medical Records", rows))
    return f"Medical Records Compilation - {patient.full_name}", sections, None


async def _generate_case_review_report(
    db: AsyncSession, patient: User, source_record_id: Optional[UUID]
) -> tuple[str, list[tuple[str, list[str]]], Optional[str]]:
    sections = []
    query = select(Case).where(Case.patient_id == patient.id).order_by(Case.submitted_at.desc())
    if source_record_id:
        query = select(Case).where(Case.id == source_record_id, Case.patient_id == patient.id)
    result = await db.execute(query)
    cases = result.scalars().all()
    if not cases:
        sections.append(("Case Review", ["No cases on file for this patient."]))
        return f"Case Review - {patient.full_name}", sections, None

    rows = []
    for c in cases:
        rows.append(
            f"Title: {c.scan_title}\nCategory: {c.scan_category or 'n/a'}\nStatus: {c.status}\n"
            f"Submitted: {c.submitted_at.isoformat() if c.submitted_at else 'n/a'}\n"
            f"Doctor: {c.doctor_id or 'n/a'}\nVerified: {c.verified_at.isoformat() if c.verified_at else 'n/a'}\n"
            f"AI Findings: {c.ai_findings or 'n/a'}\nDoctor Notes: {c.doctor_notes or 'n/a'}"
        )
    sections.append(("Case Review", rows))
    return f"Case Review Report - {patient.full_name}", sections, None


def _build_pathology_score_table(confidence_values) -> list[list[str]]:
    """Build a ReportLab table for all stored pathology scores without fabricating values."""
    if not isinstance(confidence_values, dict) or not confidence_values:
        return []
    rows: list[list[str]] = [["Pathology", "Model Score (0-1)"]]
    seen: set[str] = set()
    for label in TORCHXRAYVISION_PATHOLOGY_LABELS:
        if label in confidence_values:
            val = confidence_values[label]
            seen.add(label)
            score_str = f"{float(val):.4f}" if isinstance(val, (int, float)) and not isinstance(val, bool) else "Unavailable"
        else:
            score_str = "Unavailable"
        rows.append([label, score_str])
    # Include any extra labels returned by other models
    for label, val in confidence_values.items():
        if label in seen:
            continue
        score_str = f"{float(val):.4f}" if isinstance(val, (int, float)) and not isinstance(val, bool) else "Unavailable"
        rows.append([str(label), score_str])
    return rows


async def _generate_xray_analysis_report_with_tables(
    db: AsyncSession, patient: User, source_record_id: Optional[UUID]
) -> tuple[str, list[tuple[str, list[str]]], Optional[str], list[tuple[str, list[list[str]]]], Optional[UUID]]:
    sections: list[tuple[str, list[str]]] = [
        (
            "Patient Information",
            [
                f"Full Name: {patient.full_name}",
                f"Patient ID: {patient.id}",
                f"Role: {patient.role}",
            ],
        )
    ]
    tables: list[tuple[str, list[list[str]]]] = []
    resolved_analysis_id: Optional[UUID] = None
    scan: Optional[Scan] = None
    analyses: list[AIAnalysis] = []

    if source_record_id:
        # Accept either an AIAnalysis ID or a Scan ID owned by this patient.
        analysis_res = await db.execute(
            select(AIAnalysis).where(
                AIAnalysis.id == source_record_id,
                AIAnalysis.patient_id == patient.id,
            )
        )
        matched_analysis = analysis_res.scalar_one_or_none()
        if matched_analysis:
            analyses = [matched_analysis]
            resolved_analysis_id = matched_analysis.id
            scan_res = await db.execute(
                select(Scan).where(
                    Scan.id == matched_analysis.scan_id,
                    Scan.patient_id == patient.id,
                )
            )
            scan = scan_res.scalar_one_or_none()
        else:
            scan_res = await db.execute(
                select(Scan).where(
                    Scan.id == source_record_id,
                    Scan.patient_id == patient.id,
                )
            )
            scan = scan_res.scalar_one_or_none()
            if scan:
                a_res = await db.execute(
                    select(AIAnalysis).where(
                        AIAnalysis.scan_id == scan.id,
                        AIAnalysis.patient_id == patient.id,
                    )
                )
                found = a_res.scalar_one_or_none()
                if found:
                    analyses = [found]
                    resolved_analysis_id = found.id
            else:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Requested scan or analysis record was not found for this patient.",
                )
    else:
        result = await db.execute(
            select(AIAnalysis)
            .where(AIAnalysis.patient_id == patient.id)
            .order_by(AIAnalysis.created_at.desc())
        )
        analyses = list(result.scalars().all())
        if len(analyses) == 1:
            resolved_analysis_id = analyses[0].id
            scan_res = await db.execute(
                select(Scan).where(
                    Scan.id == analyses[0].scan_id,
                    Scan.patient_id == patient.id,
                )
            )
            scan = scan_res.scalar_one_or_none()

    if scan is not None:
        meta_rows = [
            f"Scan Title: {scan.title}",
            f"Scan ID: {scan.id}",
            f"Category: {scan.scan_category or 'n/a'}",
            f"Upload Date: {scan.created_at.isoformat() if scan.created_at else 'n/a'}",
            f"File Format: {scan.file_format}",
        ]
        if scan.width and scan.height:
            meta_rows.append(f"Resolution: {scan.width} x {scan.height}")
        sections.append(("Scan Metadata", meta_rows))

    if not analyses:
        sections.append(
            (
                "AI X-Ray Analysis",
                [
                    "No completed AI X-ray analysis results are available for this patient or scan. "
                    "No AI findings or pathology scores were generated."
                ],
            )
        )
        report_title = (
            f"X-Ray Analysis Report - {scan.title}" if scan else f"X-Ray Analysis Report - {patient.full_name}"
        )
        return report_title, sections, None, tables, None

    for a in analyses:
        status_note = (
            "Preliminary AI output for research and informational purposes only; not a diagnosis."
            if a.status == "completed"
            else f"AI analysis did not complete (status: {a.status}). No AI findings were generated."
        )
        rows = [
            f"Analysis ID: {a.id}",
            f"Scan ID: {a.scan_id}",
            f"Model: {a.model_identifier or 'n/a'} (v{a.model_version or 'n/a'})",
            f"Status: {a.status}",
            f"Analyzed: {a.created_at.isoformat() if a.created_at else 'n/a'}",
            status_note,
        ]
        if a.status == "completed":
            rows.append(f"Highest-Scoring Label: {a.predicted_class or 'n/a'}")
            rows.append(
                f"Highest Score: {a.confidence:.4f}"
                if a.confidence is not None
                else "Highest Score: n/a"
            )
            rows.append(f"Findings Note: {a.findings or 'n/a'}")
            rows.append(
                f"Grad-CAM Available: {'yes' if a.heatmap_storage_key else 'no'}"
            )
        elif a.error_message:
            rows.append(f"Details: {a.error_message}")
        sections.append(("AI X-Ray Analysis", rows))

        if a.status == "completed":
            score_rows = _build_pathology_score_table(a.confidence_values)
            if score_rows:
                table_heading = (
                    f"Pathology Prediction Scores (18 Labels) - Analysis {a.id}"
                    if len(analyses) > 1
                    else "Pathology Prediction Scores (18 Labels)"
                )
                tables.append((table_heading, score_rows))

    report_title = (
        f"X-Ray Analysis Report - {scan.title}" if scan else f"X-Ray Analysis Report - {patient.full_name}"
    )
    return report_title, sections, None, tables, resolved_analysis_id


async def _generate_xray_analysis_report(
    db: AsyncSession, patient: User, source_record_id: Optional[UUID]
) -> tuple[str, list[tuple[str, list[str]]], Optional[str]]:
    title, sections, extra, _tables, _aid = await _generate_xray_analysis_report_with_tables(
        db, patient, source_record_id
    )
    return title, sections, extra


async def create_xray_analysis_report_for_analysis(
    db: AsyncSession,
    patient: User,
    analysis: AIAnalysis,
    *,
    scan: Optional[Scan] = None,
    skip_if_exists: bool = True,
) -> GeneratedReport:
    """Create (or return existing) PDF GeneratedReport for a completed AIAnalysis."""
    if skip_if_exists:
        existing_res = await db.execute(
            select(GeneratedReport)
            .where(
                GeneratedReport.patient_id == patient.id,
                GeneratedReport.analysis_id == analysis.id,
                GeneratedReport.report_type == "xray_analysis",
            )
            .order_by(GeneratedReport.created_at.desc())
            .limit(1)
        )
        existing = existing_res.scalar_one_or_none()
        if existing is not None:
            return existing

    title, sections, extra, tables, resolved_analysis_id = (
        await _generate_xray_analysis_report_with_tables(db, patient, analysis.id)
    )
    pdf_bytes = build_pdf(
        patient=patient,
        report_type="xray_analysis",
        title=title,
        sections=sections,
        tables=tables,
        disclaimer=MEDICAL_DISCLAIMER,
        extra_note=extra,
    )
    storage = get_storage()
    report_id = uuid.uuid4()
    storage_key = storage.save(pdf_bytes, f"patients/{patient.id}/reports", ".pdf")
    report = GeneratedReport(
        id=report_id,
        patient_id=patient.id,
        report_type="xray_analysis",
        title=title[:255],
        source_record_type="xray_analysis",
        source_record_id=analysis.scan_id,
        document_id=None,
        analysis_id=resolved_analysis_id,
        storage_key=storage_key,
        file_size_bytes=len(pdf_bytes),
        page_count=None,
        generation_status="completed",
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return report


async def _generate_ocr_document_report(
    db: AsyncSession, patient: User, source_record_id: Optional[UUID], document_id: Optional[UUID]
) -> tuple[str, list[tuple[str, list[str]]], Optional[str]]:
    sections = []
    query = select(OcrResult).where(OcrResult.patient_id == patient.id).order_by(OcrResult.processed_at.desc())
    if source_record_id:
        query = select(OcrResult).where(OcrResult.id == source_record_id, OcrResult.patient_id == patient.id)
    if document_id:
        query = select(OcrResult).where(OcrResult.document_id == document_id, OcrResult.patient_id == patient.id)
    result = await db.execute(query)
    ocrs = result.scalars().all()
    if not ocrs:
        sections.append(("OCR Extraction", ["No OCR extraction results are available for this patient."]))
        return f"OCR Document Report - {patient.full_name}", sections, None

    rows = []
    for o in ocrs:
        rows.append(
            f"Status: {o.status}\nEngine: {o.engine or 'n/a'} (v{o.engine_version or 'n/a'})\n"
            f"Processed: {o.processed_at.isoformat() if o.processed_at else 'n/a'}\n"
            f"Extracted Text (machine-extracted, may be inaccurate):\n{o.extracted_text or '(none)'}"
        )
    sections.append(("OCR Extraction Results", rows))
    return f"OCR Document Report - {patient.full_name}", sections, None


def _strip_code_fences(raw: str) -> str:
    """Strip surrounding markdown code fences (including unclosed trailing fences)."""
    candidate = raw.strip()
    if candidate.startswith("```"):
        lines = candidate.splitlines()
        if lines and lines[0].lstrip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        candidate = "\n".join(lines).strip()
    return candidate


def _try_parse_json_dict(raw: str) -> dict | None:
    """Parse a dict from valid JSON, fenced JSON, or text containing a JSON object."""
    if not isinstance(raw, str):
        return None
    candidate = _strip_code_fences(raw)
    if not candidate:
        return None

    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed
        if isinstance(parsed, str):
            nested = json.loads(parsed)
            if isinstance(nested, dict):
                return nested
    except ValueError:
        pass

    decoder = json.JSONDecoder()
    idx = candidate.find("{")
    while idx != -1:
        try:
            obj, _ = decoder.raw_decode(candidate[idx:])
            if isinstance(obj, dict) and any(
                k in obj
                for k in (
                    "simplifiedOverview",
                    "termBreakdowns",
                    "findingsExplanation",
                    "importantObservations",
                    "doctorQuestions",
                    "questionsForDoctor",
                )
            ):
                return obj
        except ValueError:
            pass
        idx = candidate.find("{", idx + 1)
    return None


def _looks_like_json_payload(value: str) -> bool:
    stripped = value.lstrip()
    if not stripped.startswith("{"):
        return False
    return any(
        key in stripped
        for key in (
            '"simplifiedOverview"',
            '"termBreakdowns"',
            '"findingsExplanation"',
            '"importantObservations"',
            '"doctorQuestions"',
            '"questionsForDoctor"',
        )
    )


def _unescape_json_fragment(value: str) -> str:
    """Safely unescape a JSON string fragment captured via regex."""
    try:
        return json.loads(f'"{value}"')
    except ValueError:
        return value.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")


def _recover_truncated_simplification_json(raw: str) -> dict | None:
    """Recover completed fields when an LLM JSON response was truncated mid-output."""
    candidate = _strip_code_fences(raw)
    if not _looks_like_json_payload(candidate):
        return None

    recovered: dict = {}

    def _extract_string_field(name: str) -> str | None:
        m = re.search(rf'"{name}"\s*:\s*"((?:\\.|[^"\\])*)"', candidate, re.DOTALL)
        if m:
            return _unescape_json_fragment(m.group(1)).strip()
        return None

    overview = _extract_string_field("simplifiedOverview")
    if overview:
        recovered["simplifiedOverview"] = overview

    findings = _extract_string_field("findingsExplanation")
    if findings:
        recovered["findingsExplanation"] = findings

    # Recover completed objects inside termBreakdowns
    terms_match = re.search(r'"termBreakdowns"\s*:\s*\[', candidate)
    if terms_match:
        decoder = json.JSONDecoder()
        pos = terms_match.end()
        recovered_terms = []
        while pos < len(candidate):
            obj_start = candidate.find("{", pos)
            if obj_start == -1:
                break
            try:
                obj, end_pos = decoder.raw_decode(candidate[obj_start:])
                if isinstance(obj, dict):
                    recovered_terms.append(obj)
                pos = obj_start + end_pos
            except ValueError:
                break
        if recovered_terms:
            recovered["termBreakdowns"] = recovered_terms

    # Recover completed string arrays for importantObservations / doctorQuestions / questionsForDoctor
    for array_key in ("importantObservations", "doctorQuestions", "questionsForDoctor"):
        arr_match = re.search(rf'"{array_key}"\s*:\s*\[(.*?)\]', candidate, re.DOTALL)
        if arr_match:
            items = [
                _unescape_json_fragment(m.group(1)).strip()
                for m in re.finditer(r'"((?:\\.|[^"\\])*)"', arr_match.group(1))
            ]
            items = [i for i in items if i]
            if items:
                recovered[array_key] = items

    return recovered or None


def _normalize_term_list(raw_terms) -> list[dict]:
    terms: list[dict] = []
    if not isinstance(raw_terms, list):
        return terms
    for item in raw_terms[:50]:
        if not isinstance(item, dict):
            continue
        term = item.get("term") or item.get("medicalTerm")
        simple = item.get("simpleMeaning") or item.get("plainExplanation")
        context = item.get("context") or item.get("generalMeaning")
        if (
            isinstance(term, str)
            and isinstance(simple, str)
            and term.strip()
            and simple.strip()
        ):
            entry: dict[str, str] = {
                "term": term.strip()[:200],
                "simpleMeaning": simple.strip()[:1000],
            }
            if isinstance(context, str) and context.strip():
                entry["context"] = context.strip()[:1000]
            terms.append(entry)
    return terms


def _normalize_string_list(raw_items, limit: int = 30) -> list[str]:
    if not isinstance(raw_items, list):
        return []
    out: list[str] = []
    for item in raw_items[:limit]:
        if isinstance(item, str) and item.strip():
            out.append(item.strip()[:500])
    return out


def _parse_simplification_output(answer: str) -> dict:
    text = answer.strip()
    data = _try_parse_json_dict(text)

    if data is None:
        data = _recover_truncated_simplification_json(text)

    # Unwrap nested JSON serialized inside simplifiedOverview (up to 3 levels)
    if isinstance(data, dict):
        for _ in range(3):
            ov = data.get("simplifiedOverview")
            if isinstance(ov, str) and _looks_like_json_payload(ov):
                nested = _try_parse_json_dict(ov) or _recover_truncated_simplification_json(ov)
                if isinstance(nested, dict):
                    merged = dict(data)
                    merged.pop("simplifiedOverview", None)
                    for k, v in nested.items():
                        if k not in merged or not merged[k]:
                            merged[k] = v
                    data = merged
                    continue
            break

    if not isinstance(data, dict):
        if _looks_like_json_payload(text):
            return {
                "simplifiedOverview": (
                    "The AI service returned an incomplete structured response that could "
                    "not be parsed cleanly. Please try clicking Simplify Report again."
                ),
                "termBreakdowns": [],
                "findingsExplanation": None,
                "importantObservations": [],
                "doctorQuestions": [],
            }
        return {
            "simplifiedOverview": text[:4000],
            "termBreakdowns": [],
            "findingsExplanation": None,
            "importantObservations": [],
            "doctorQuestions": [],
        }

    overview = data.get("simplifiedOverview")
    overview = overview.strip()[:4000] if isinstance(overview, str) else ""
    if not overview or _looks_like_json_payload(overview):
        overview = (
            "The AI service returned a structured response without a readable summary. "
            "Please review the extracted sections below or try again."
        )

    terms = _normalize_term_list(data.get("termBreakdowns"))

    findings_explanation = data.get("findingsExplanation")
    findings_explanation = (
        findings_explanation.strip()[:4000]
        if isinstance(findings_explanation, str)
        and findings_explanation.strip()
        and not _looks_like_json_payload(findings_explanation)
        else None
    )

    important_observations = _normalize_string_list(data.get("importantObservations"), limit=30)
    doctor_questions = _normalize_string_list(
        data.get("doctorQuestions") or data.get("questionsForDoctor"),
        limit=20,
    )

    return {
        "simplifiedOverview": overview,
        "termBreakdowns": terms,
        "findingsExplanation": findings_explanation,
        "importantObservations": important_observations,
        "doctorQuestions": doctor_questions,
    }


SIMPLIFICATION_DISCLAIMER = (
    "This simplification is for educational and informational purposes only. "
    "AI model scores are AI predictions and do not establish a diagnosis, "
    "disease probability, or treatment plan. All findings must be reviewed by "
    "a qualified healthcare professional."
)


_TECHNICAL_OBSERVATION_PATTERN = re.compile(
    r"(?i)(analysis id|scan id|grad-?cam|torchxrayvision|densenet|hosted-kaggle|"
    r"model\s*:|analyzed\s*:|patient id|"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|"
    r"\d{4}-\d{2}-\d{2}t\d{2}:\d{2})"
)


def _filter_patient_friendly_observations(observations: list[str]) -> list[str]:
    """Remove raw technical identifiers/metadata from patient-facing observations."""
    return [obs for obs in observations if not _TECHNICAL_OBSERVATION_PATTERN.search(obs)]


def _build_scan_summaries(
    analyses: list[AIAnalysis],
    scans_by_id: dict[UUID, Scan],
) -> list[dict]:
    """Build deterministic, per-scan patient-friendly summaries and technical metadata."""
    summaries: list[dict] = []
    for idx, analysis in enumerate(analyses, start=1):
        scan = scans_by_id.get(analysis.scan_id)
        scan_label = f"Scan {idx}"
        score_map: dict[str, Optional[float]] = {}
        highest_label: Optional[str] = None
        highest_score: Optional[float] = None

        if analysis.status == "completed":
            raw_cv = analysis.confidence_values if isinstance(analysis.confidence_values, dict) else {}
            for label in TORCHXRAYVISION_PATHOLOGY_LABELS:
                val = raw_cv.get(label)
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    num = float(val)
                    score_map[label] = num if num == num and abs(num) != float("inf") else None
                else:
                    score_map[label] = None

            highest_label = (analysis.predicted_class or "").strip() or None
            if (
                isinstance(analysis.confidence, (int, float))
                and not isinstance(analysis.confidence, bool)
            ):
                conf = float(analysis.confidence)
                if conf == conf and abs(conf) != float("inf"):
                    highest_score = conf

            if highest_label and highest_score is not None:
                observation = (
                    f"{scan_label}: Highest AI prediction – {highest_label} ({highest_score:.4f})."
                )
            elif highest_label:
                observation = (
                    f"{scan_label}: Highest AI prediction – {highest_label} (score unavailable)."
                )
            else:
                observation = (
                    f"{scan_label}: Completed AI analysis available; no highest-scoring prediction recorded."
                )
        else:
            observation = (
                f"{scan_label}: AI analysis did not complete (status: {analysis.status}). "
                "No AI prediction scores available."
            )

        summaries.append(
            {
                "scanLabel": scan_label,
                "scanId": str(analysis.scan_id),
                "scanTitle": scan.title if scan else None,
                "analysisId": str(analysis.id),
                "analyzedAt": analysis.created_at.isoformat() if analysis.created_at else None,
                "modelIdentifier": analysis.model_identifier,
                "modelVersion": analysis.model_version,
                "gradCamAvailable": bool(analysis.heatmap_storage_key),
                "status": analysis.status,
                "highestLabel": highest_label,
                "highestScore": highest_score,
                "observation": observation,
                "scores": score_map,
            }
        )
    return summaries


def _extract_pdf_text(pdf_source: bytes | Path, max_chars: int = 20000) -> str:
    """Extract text from a stored PDF safely using PyMuPDF."""
    import fitz

    if isinstance(pdf_source, (bytes, bytearray)):
        doc = fitz.open(stream=bytes(pdf_source), filetype="pdf")
    else:
        doc = fitz.open(str(pdf_source))
    try:
        chunks = [page.get_text("text") for page in doc]
    finally:
        doc.close()
    text = "\n".join(c for c in chunks if c).strip()
    return text[:max_chars]


GENERATORS = {
    "patient_summary": _generate_patient_summary,
    "medical_records": _generate_medical_records_report,
    "case_review": _generate_case_review_report,
    "xray_analysis": _generate_xray_analysis_report,
    "ocr_document": _generate_ocr_document_report,
}


@router.post(
    "/patient/reports/generate",
    response_model=GeneratedReportResponse,
    status_code=status.HTTP_201_CREATED,
    responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def generate_patient_report(
    request: ReportGenerateRequest,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Generate a PDF report from actual stored data for the authenticated patient."""
    report_type = (request.reportType or "").strip().lower()
    if report_type not in REPORT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported report type. Use: {', '.join(REPORT_TYPES)}.",
        )

    source_record_id = None
    if request.sourceRecordId:
        try:
            source_record_id = UUID(request.sourceRecordId)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid source record ID.",
            )

    document_id = None
    analysis_id = None
    tables: list[tuple[str, list[list[str]]]] = []
    if report_type == "ocr_document" and request.sourceRecordId:
        document_id = source_record_id

    if report_type == "xray_analysis":
        title, sections, extra, tables, analysis_id = (
            await _generate_xray_analysis_report_with_tables(
                db, current_user, source_record_id
            )
        )
    else:
        generator = GENERATORS[report_type]
        title, sections, extra = await generator(db, current_user, source_record_id)

    pdf_bytes = build_pdf(
        patient=current_user,
        report_type=report_type,
        title=request.title or title,
        sections=sections,
        tables=tables,
        disclaimer=MEDICAL_DISCLAIMER,
        extra_note=extra,
    )

    storage = get_storage()
    report_id = uuid.uuid4()
    storage_key = storage.save(
        pdf_bytes,
        f"patients/{current_user.id}/reports",
        ".pdf",
    )

    report = GeneratedReport(
        id=report_id,
        patient_id=current_user.id,
        report_type=report_type,
        title=(request.title or title)[:255],
        source_record_type=report_type,
        source_record_id=source_record_id,
        document_id=document_id,
        analysis_id=analysis_id,
        storage_key=storage_key,
        file_size_bytes=len(pdf_bytes),
        page_count=None,
        generation_status="completed",
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return _report_to_response(report)


@router.post(
    "/patient/reports/simplify",
    response_model=SimplificationResult,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
async def simplify_patient_report(
    request: SimplifyReportRequest,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
):
    """Generate a plain-language explanation of a stored report or supplied text.

    Supports both legacy MedicalReport records and GeneratedReport PDF records
    (including X-ray analysis PDFs with 18 TorchXRayVision prediction scores).
    The source report is never modified, and no sensitive content is logged.
    """
    report_id = None
    report_title = None
    report_date = None
    report_source = "manual_text"
    source_text = ""
    scan_summaries: list[dict] = []

    if request.reportId:
        result = await db.execute(
            select(MedicalReport).where(
                MedicalReport.id == request.reportId,
                MedicalReport.patient_id == current_user.id,
            )
        )
        report = result.scalar_one_or_none()
        if report:
            parts = [report.title]
            if report.summary:
                parts.append(report.summary)
            parts.extend(_parse_key_findings(report.key_findings))
            if report.doctor_notes:
                parts.append(report.doctor_notes)
            source_text = "\n\n".join(parts)
            report_id = str(report.id)
            report_title = report.title
            report_date = report.created_at.isoformat() if report.created_at else None
            report_source = "medical_report"
        else:
            gen_result = await db.execute(
                select(GeneratedReport).where(
                    GeneratedReport.id == request.reportId,
                    GeneratedReport.patient_id == current_user.id,
                )
            )
            gen_report = gen_result.scalar_one_or_none()
            if not gen_report:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Medical report not found.",
                )

            pdf_text = ""
            try:
                pdf_bytes = _report_storage_bytes(gen_report)
                pdf_text = _extract_pdf_text(pdf_bytes, max_chars=20000)
            except (HTTPException, StorageError, OSError, RuntimeError):
                pdf_text = ""

            extra_parts: list[str] = []
            report_analyses: list[AIAnalysis] = []
            if gen_report.analysis_id:
                analysis_res = await db.execute(
                    select(AIAnalysis).where(
                        AIAnalysis.id == gen_report.analysis_id,
                        AIAnalysis.patient_id == current_user.id,
                    )
                )
                matched = analysis_res.scalar_one_or_none()
                if matched:
                    report_analyses = [matched]
            elif gen_report.report_type == "xray_analysis":
                if gen_report.source_record_id:
                    a_res = await db.execute(
                        select(AIAnalysis).where(
                            AIAnalysis.scan_id == gen_report.source_record_id,
                            AIAnalysis.patient_id == current_user.id,
                        )
                    )
                    report_analyses = list(a_res.scalars().all())
                else:
                    a_res = await db.execute(
                        select(AIAnalysis)
                        .where(AIAnalysis.patient_id == current_user.id)
                        .order_by(AIAnalysis.created_at.desc())
                    )
                    report_analyses = list(a_res.scalars().all())

            if report_analyses:
                scan_ids = list({a.scan_id for a in report_analyses})
                scans_res = await db.execute(
                    select(Scan).where(
                        Scan.id.in_(scan_ids),
                        Scan.patient_id == current_user.id,
                    )
                )
                scans_by_id = {s.id: s for s in scans_res.scalars().all()}
                scan_summaries = _build_scan_summaries(report_analyses, scans_by_id)

                for summary in scan_summaries:
                    score_lines = [
                        f"{summary['scanLabel']}"
                        + (f" ({summary['scanTitle']})" if summary.get("scanTitle") else "")
                        + f" – status: {summary['status']}",
                        f"Summary: {summary['observation']}",
                    ]
                    if summary["scores"]:
                        score_lines.append(
                            "AI Prediction Scores (not confirmed probabilities or diagnoses):"
                        )
                        for label in TORCHXRAYVISION_PATHOLOGY_LABELS:
                            val = summary["scores"].get(label)
                            if val is not None:
                                score_lines.append(f"- {label}: {val:.4f}")
                            else:
                                score_lines.append(f"- {label}: Unavailable")
                    extra_parts.append("\n".join(score_lines))

            if pdf_text:
                source_text = pdf_text
                if extra_parts and "Pathology Prediction Scores" not in pdf_text:
                    source_text = f"{pdf_text}\n\n" + "\n\n".join(extra_parts)
            elif extra_parts:
                source_text = f"{gen_report.title}\n\n" + "\n\n".join(extra_parts)
            else:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Stored PDF report content could not be extracted for simplification.",
                )

            report_id = str(gen_report.id)
            report_title = gen_report.title
            report_date = gen_report.created_at.isoformat() if gen_report.created_at else None
            report_source = "generated_report"
    else:
        source_text = request.reportText or ""

    source_text = source_text.strip()[:20000]
    if not source_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Report content is empty.",
        )

    try:
        messages = build_simplification_messages(source_text)
        sig = inspect.signature(llm.generate)
        if "json_mode" in sig.parameters and "max_tokens" in sig.parameters:
            answer = await llm.generate(
                messages,
                max_tokens=max(settings.LLM_MAX_TOKENS, 2200),
                json_mode=True,
            )
        else:
            answer = await llm.generate(messages)
    except LLMUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "AI language model is not configured. Set LLM_BASE_URL and "
                "LLM_MODEL, then try again."
            ),
        )
    except LLMError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI language provider is unavailable. Please try again later.",
        )

    parsed = _parse_simplification_output(answer)
    if scan_summaries:
        # Use deterministic, patient-friendly per-scan observations as the
        # primary list so raw UUIDs, model IDs, timestamps, and Grad-CAM flags
        # never crowd out the main patient-facing section.
        parsed["importantObservations"] = [s["observation"] for s in scan_summaries]
    else:
        parsed["importantObservations"] = _filter_patient_friendly_observations(
            parsed.get("importantObservations", [])
        )

    return SimplificationResult(
        reportId=report_id,
        reportTitle=report_title,
        reportDate=report_date,
        reportSource=report_source,
        scanSummaries=scan_summaries,
        disclaimer=SIMPLIFICATION_DISCLAIMER,
        **parsed,
    )


@router.get(
    "/patient/generated-reports",
    response_model=list[GeneratedReportResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_patient_reports(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List the authenticated patient's generated reports."""
    result = await db.execute(
        select(GeneratedReport)
        .where(GeneratedReport.patient_id == current_user.id)
        .order_by(GeneratedReport.created_at.desc())
    )
    return [_report_to_response(report) for report in result.scalars().all()]


@router.get(
    "/patient/reports/{report_id}/download",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def download_patient_report(
    report_id: UUID,
    inline: bool = Query(False),
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Download (or view inline) a generated report owned by the authenticated patient."""
    report = await _report_or_404(db, report_id, current_user.id)
    data = _report_storage_bytes(report)
    disposition = "inline" if inline else "attachment"
    safe_name = f"{(report.title or 'report').replace(chr(34), '')}.pdf"
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="{safe_name}"'},
    )


@router.post(
    "/doctor/reports/generate",
    response_model=GeneratedReportResponse,
    status_code=status.HTTP_201_CREATED,
    responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def generate_doctor_report(
    request: ReportGenerateRequest,
    patientId: Optional[UUID] = Query(None),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Generate a case review PDF report for a patient the doctor is authorized to treat."""
    if not patientId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="patientId is required for doctor reports.",
        )
    patient = await _get_patient_or_404(db, patientId)
    if not await _doctor_can_access_patient(db, current_user.id, patient.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to generate reports for this patient.",
        )

    report_type = (request.reportType or "").strip().lower()
    if report_type not in ("case_review", "xray_analysis", "patient_summary", "medical_records", "ocr_document"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported report type. Use: {', '.join(REPORT_TYPES)}.",
        )

    source_record_id = None
    if request.sourceRecordId:
        try:
            source_record_id = UUID(request.sourceRecordId)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid source record ID.",
            )

    document_id = None
    analysis_id = None
    if report_type == "ocr_document" and request.sourceRecordId:
        document_id = source_record_id
    if report_type == "xray_analysis" and request.sourceRecordId:
        analysis_id = source_record_id

    generator = GENERATORS[report_type]
    title, sections, extra = await generator(db, patient, source_record_id)

    pdf_bytes = build_pdf(
        patient=patient,
        report_type=report_type,
        title=request.title or title,
        sections=sections,
        disclaimer=MEDICAL_DISCLAIMER,
        extra_note=extra,
    )

    storage = get_storage()
    report_id = uuid.uuid4()
    storage_key = storage.save(
        pdf_bytes,
        f"patients/{patient.id}/reports",
        ".pdf",
    )

    report = GeneratedReport(
        id=report_id,
        patient_id=patient.id,
        report_type=report_type,
        title=(request.title or title)[:255],
        source_record_type=report_type,
        source_record_id=source_record_id,
        document_id=document_id,
        analysis_id=analysis_id,
        storage_key=storage_key,
        file_size_bytes=len(pdf_bytes),
        page_count=None,
        generation_status="completed",
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return _report_to_response(report, prefix="/doctor")


@router.get(
    "/doctor/reports",
    response_model=list[GeneratedReportResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def list_doctor_reports(
    patientId: UUID = Query(...),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List generated reports for a patient the doctor is authorized to treat."""
    patient = await _get_patient_or_404(db, patientId)
    if not await _doctor_can_access_patient(db, current_user.id, patient.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this patient's reports.",
        )
    result = await db.execute(
        select(GeneratedReport)
        .where(GeneratedReport.patient_id == patient.id)
        .order_by(GeneratedReport.created_at.desc())
    )
    return [_report_to_response(report, prefix="/doctor") for report in result.scalars().all()]


@router.get(
    "/doctor/reports/{report_id}/download",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def download_doctor_report(
    report_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Download a generated report for an authorized patient."""
    report = await _doctor_report_or_404(db, report_id, current_user.id)
    data = _report_storage_bytes(report)
    safe_name = f"{(report.title or 'report').replace(chr(34), '')}.pdf"
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


async def _delete_report_storage_file(report: GeneratedReport) -> None:
    """Remove the stored PDF for a report. Best-effort: ignore missing files."""
    storage_key = report.storage_key
    try:
        get_storage().delete(storage_key)
    except StorageError:
        # Storage key was invalid or unreadable; the DB row is authoritative.
        pass


@router.delete(
    "/patient/generated-reports/{report_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def delete_patient_generated_report(
    report_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Delete a generated report owned by the authenticated patient.

    Only the generated report record and its stored PDF are removed.
    Source scans, AI analyses and other records are untouched.
    """
    report = await _report_or_404(db, report_id, current_user.id)
    await db.delete(report)
    await db.commit()
    await _delete_report_storage_file(report)
    return {"message": "Report deleted successfully."}


@router.delete(
    "/doctor/generated-reports/{report_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def delete_doctor_generated_report(
    report_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Delete a generated report for a patient the doctor is authorized to treat."""
    report = await _doctor_report_or_404(db, report_id, current_user.id)
    await db.delete(report)
    await db.commit()
    await _delete_report_storage_file(report)
    return {"message": "Report deleted successfully."}