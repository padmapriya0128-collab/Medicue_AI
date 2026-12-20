import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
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
from app.services.pdf_report import build_pdf, MEDICAL_DISCLAIMER
from app.services.storage import get_storage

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


def _report_storage_path(report: GeneratedReport):
    return get_storage().path(report.storage_key)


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


async def _generate_xray_analysis_report(
    db: AsyncSession, patient: User, source_record_id: Optional[UUID]
) -> tuple[str, list[tuple[str, list[str]]], Optional[str]]:
    sections = []
    query = select(AIAnalysis).where(AIAnalysis.patient_id == patient.id).order_by(AIAnalysis.created_at.desc())
    if source_record_id:
        query = select(AIAnalysis).where(AIAnalysis.id == source_record_id, AIAnalysis.patient_id == patient.id)
    result = await db.execute(query)
    analyses = result.scalars().all()
    if not analyses:
        sections.append(
            ("AI X-Ray Analysis", ["No genuine AI X-ray analysis results are available for this patient."])
        )
        return f"X-Ray Analysis Report - {patient.full_name}", sections, None

    rows = []
    for a in analyses:
        rows.append(
            f"Model: {a.model_identifier or 'n/a'} (v{a.model_version or 'n/a'})\n"
            f"Status: {a.status}\n"
            f"Predicted Class: {a.predicted_class or 'n/a'}\n"
            f"Confidence: {a.confidence if a.confidence is not None else 'n/a'}\n"
            f"Findings: {a.findings or 'n/a'}\n"
            f"Grad-CAM Available: {'yes' if a.heatmap_storage_key else 'no'}\n"
            f"Analyzed: {a.created_at.isoformat() if a.created_at else 'n/a'}"
        )
    sections.append(("AI X-Ray Analysis (preliminary, non-diagnostic)", rows))
    return f"X-Ray Analysis Report - {patient.full_name}", sections, None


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


def _parse_simplification_output(answer: str) -> dict:
    text = answer.strip()
    candidate = text
    if candidate.startswith("```"):
        lines = candidate.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        candidate = "\n".join(lines).strip()

    data = None
    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            data = parsed
    except ValueError:
        decoder = json.JSONDecoder()
        start = candidate.find("{")
        if start != -1:
            try:
                data, _ = decoder.raw_decode(candidate[start:])
            except ValueError:
                data = None

    if not isinstance(data, dict):
        return {
            "simplifiedOverview": text,
            "termBreakdowns": [],
            "questionsForDoctor": [],
        }

    overview = data.get("simplifiedOverview")
    overview = overview.strip()[:4000] if isinstance(overview, str) else ""
    if not overview:
        overview = text[:4000]

    terms = []
    raw_terms = data.get("termBreakdowns")
    if isinstance(raw_terms, list):
        for item in raw_terms[:50]:
            if not isinstance(item, dict):
                continue
            term = item.get("medicalTerm")
            explanation = item.get("plainExplanation")
            if (
                isinstance(term, str)
                and isinstance(explanation, str)
                and term.strip()
                and explanation.strip()
            ):
                terms.append(
                    {
                        "medicalTerm": term.strip()[:200],
                        "plainExplanation": explanation.strip()[:1000],
                    }
                )

    questions = []
    raw_questions = data.get("questionsForDoctor")
    if isinstance(raw_questions, list):
        for item in raw_questions[:20]:
            if isinstance(item, str) and item.strip():
                questions.append(item.strip()[:500])

    return {
        "simplifiedOverview": overview,
        "termBreakdowns": terms,
        "questionsForDoctor": questions,
    }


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
    if report_type == "ocr_document" and request.sourceRecordId:
        document_id = source_record_id
    if report_type == "xray_analysis" and request.sourceRecordId:
        analysis_id = source_record_id

    generator = GENERATORS[report_type]
    title, sections, extra = await generator(db, current_user, source_record_id)

    pdf_bytes = build_pdf(
        patient=current_user,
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

    The source report is never modified. The output is labeled as an AI-generated
    explanation and contains only information present in the supplied source.
    """
    report_id = None
    if request.reportId:
        result = await db.execute(
            select(MedicalReport).where(
                MedicalReport.id == request.reportId,
                MedicalReport.patient_id == current_user.id,
            )
        )
        report = result.scalar_one_or_none()
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical report not found.",
            )
        parts = [report.title]
        if report.summary:
            parts.append(report.summary)
        parts.extend(_parse_key_findings(report.key_findings))
        if report.doctor_notes:
            parts.append(report.doctor_notes)
        source_text = "\n\n".join(parts)
        report_id = str(report.id)
    else:
        source_text = request.reportText or ""

    source_text = source_text.strip()
    if not source_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Report content is empty.",
        )

    try:
        answer = await llm.generate(build_simplification_messages(source_text))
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
    return SimplificationResult(reportId=report_id, **parsed)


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
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Download a generated report owned by the authenticated patient."""
    report = await _report_or_404(db, report_id, current_user.id)
    path = _report_storage_path(report)
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"{report.title or 'report'}.pdf",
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
    path = _report_storage_path(report)
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"{report.title or 'report'}.pdf",
    )