import uuid
from pathlib import Path
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_role
from app.api.v1.medical_records import _doctor_can_access_patient, _get_patient_or_404
from app.core.config import settings
from app.core.database import get_db
from app.models.user import AIAnalysis, Appointment, Case, Scan, User
from app.schemas.auth import (
    ImageComparisonStatusResponse,
    PathologyComparisonResponse,
    ScanComparisonResponse,
    ScanComparisonScan,
    ScanResponse,
    ErrorResponse,
)
from app.services.comparison import (
    AnalysisSnapshot,
    PathologyComparisonItem,
    compare_analyses,
)
from app.services.imaging import (
    UploadValidationError,
    create_processed,
    validate_upload,
)
from app.services.storage import StorageError, get_storage

router = APIRouter()


def _scan_to_response(scan: Scan, prefix: str = "/patient") -> ScanResponse:
    return ScanResponse(
        id=str(scan.id),
        title=scan.title,
        scanCategory=scan.scan_category,
        uploadedAt=scan.created_at.isoformat(),
        status="uploaded" if scan.processing_status == "processed" else "analyzing",
        imageUrl=f"{prefix}/scans/{scan.id}/view",
        resolution=(
            f"{scan.width}x{scan.height}"
            if scan.width and scan.height
            else None
        ),
        processingStatus=scan.processing_status,
        uploadedById=str(scan.uploaded_by_id) if scan.uploaded_by_id else None,
        isIndependent=scan.patient_id is None,
    )


def _safe_title(filename: str) -> str:
    stem = Path(filename).stem.strip()
    return (stem[:255] or "X-ray scan")


async def _patient_scan_or_404(
    db: AsyncSession, scan_id: UUID, patient_id: UUID
) -> Scan:
    result = await db.execute(
        select(Scan).where(
            Scan.id == scan_id,
            Scan.patient_id == patient_id,
        )
    )
    scan = result.scalar_one_or_none()
    if not scan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found.",
        )
    return scan


async def _doctor_scan_or_404(
    db: AsyncSession, scan_id: UUID, doctor_id: UUID
) -> Scan:
    result = await db.execute(select(Scan).where(Scan.id == scan_id))
    scan = result.scalar_one_or_none()
    if not scan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found.",
        )
    if scan.patient_id is None:
        # Independent doctor-owned upload: accessible only to the uploader.
        if scan.uploaded_by_id != doctor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access this scan.",
            )
        return scan
    if not await _doctor_can_access_patient(db, doctor_id, scan.patient_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this scan.",
        )
    return scan


def _scan_response_bytes(scan: Scan, *, prefer_processed: bool) -> tuple[bytes, str]:
    storage = get_storage()
    candidates: list[tuple[str, str]] = []
    if prefer_processed and scan.processed_storage_key:
        candidates.append((scan.processed_storage_key, "image/png"))
    if scan.storage_key:
        candidates.append((scan.storage_key, scan.mime_type))

    for key, media_type in candidates:
        if key.startswith(("http://", "https://")):
            continue
        try:
            data = storage.read(key)
        except (FileNotFoundError, StorageError, OSError):
            continue
        return data, media_type

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Scan image file is unavailable.",
    )


@router.post(
    "/patient/scans/upload",
    response_model=ScanResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def upload_scan(
    file: UploadFile = File(...),
    scanCategory: Optional[str] = Form(None),
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Upload an X-ray image or DICOM scan owned by the authenticated patient."""
    max_bytes = settings.MAX_XRAY_SIZE_MB * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail="Uploaded file exceeds the maximum allowed size.",
        )
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    raw_name = (file.filename or "scan").replace("\\", "/")
    original_filename = Path(raw_name).name[:255] or "scan"

    try:
        validated = validate_upload(original_filename, data)
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    storage = get_storage()
    scan_id = uuid.uuid4()
    extension = Path(original_filename).suffix.lower()
    original_key = storage.save(
        data,
        f"patients/{current_user.id}/scans",
        extension,
    )

    processed_key = None
    processing_status = "processed"
    try:
        if validated.pixel_readable:
            processed_data = create_processed(data, validated.file_format)
            processed_key = storage.save(
                processed_data,
                f"patients/{current_user.id}/processed",
                ".png",
            )
        else:
            processing_status = "pending_processing"
    except Exception:
        storage.delete(original_key)
        if processed_key:
            storage.delete(processed_key)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded image could not be processed.",
        )

    scan = Scan(
        id=scan_id,
        patient_id=current_user.id,
        uploaded_by_id=current_user.id,
        title=_safe_title(original_filename),
        scan_category=scanCategory[:100] if scanCategory else None,
        original_filename=original_filename,
        storage_key=original_key,
        processed_storage_key=processed_key,
        file_format=validated.file_format,
        mime_type=validated.mime_type,
        file_size_bytes=len(data),
        width=validated.width,
        height=validated.height,
        processing_status=processing_status,
    )
    try:
        db.add(scan)
        await db.commit()
    except Exception:
        await db.rollback()
        for key in (original_key, processed_key):
            if key:
                try:
                    storage.delete(key)
                except (StorageError, OSError):
                    pass
        raise
    await db.refresh(scan)
    return _scan_to_response(scan)


@router.get(
    "/patient/scans/compare",
    response_model=ScanComparisonResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def compare_patient_scans(
    baselineId: UUID,
    followupId: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Compare two scans belonging to the authenticated patient using metadata and recorded analyses."""
    if baselineId == followupId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Baseline and follow-up scans must be different.",
        )

    result = await db.execute(
        select(Scan).where(
            Scan.id.in_([baselineId, followupId]),
            Scan.patient_id == current_user.id,
        )
    )
    scans = {scan.id: scan for scan in result.scalars().all()}
    baseline = scans.get(baselineId)
    followup = scans.get(followupId)
    if not baseline or not followup:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both scans were not found for this patient.",
        )

    analyses_result = await db.execute(
        select(AIAnalysis).where(AIAnalysis.scan_id.in_([baseline.id, followup.id]))
    )
    analyses = {analysis.scan_id: analysis for analysis in analyses_result.scalars().all()}

    def _comparison_scan(scan: Scan, analysis: AIAnalysis | None) -> ScanComparisonScan:
        return ScanComparisonScan(
            id=str(scan.id),
            title=scan.title,
            scanCategory=scan.scan_category,
            uploadedAt=scan.created_at.isoformat(),
            examinationDate=None,
            dateSource="upload_date",
            dateLabel="Upload date",
            status="uploaded" if scan.processing_status == "processed" else "analyzing",
            imageUrl=f"/patient/scans/{scan.id}/view",
            resolution=(
                f"{scan.width}x{scan.height}"
                if scan.width and scan.height
                else None
            ),
            viewType=None,
            exposure=None,
            analysisId=str(analysis.id) if analysis else None,
            analysisStatus=analysis.status if analysis else None,
            modelIdentifier=analysis.model_identifier if analysis else None,
            modelVersion=analysis.model_version if analysis else None,
            predictedClass=analysis.predicted_class if analysis else None,
            confidence=analysis.confidence if analysis else None,
            findings=analysis.findings if analysis else None,
        )

    def _to_pathology_response(item: PathologyComparisonItem) -> PathologyComparisonResponse:
        return PathologyComparisonResponse(
            label=item.label,
            baselineScore=item.baseline_score,
            followupScore=item.followup_score,
            scoreDifference=item.score_difference,
            baselineDetected=item.baseline_detected,
            followupDetected=item.followup_detected,
            direction=item.direction,
            meaningfulChange=item.meaningful_change,
            category=item.category,
            explanation=item.explanation,
        )

    baseline_analysis = analyses.get(baseline.id)
    followup_analysis = analyses.get(followup.id)

    baseline_snapshot = (
        AnalysisSnapshot(
            analysis_id=str(baseline_analysis.id),
            scan_id=str(baseline_analysis.scan_id),
            status=baseline_analysis.status,
            model_identifier=baseline_analysis.model_identifier,
            model_version=baseline_analysis.model_version,
            confidence_values=baseline_analysis.confidence_values,
        )
        if baseline_analysis is not None
        else None
    )
    followup_snapshot = (
        AnalysisSnapshot(
            analysis_id=str(followup_analysis.id),
            scan_id=str(followup_analysis.scan_id),
            status=followup_analysis.status,
            model_identifier=followup_analysis.model_identifier,
            model_version=followup_analysis.model_version,
            confidence_values=followup_analysis.confidence_values,
        )
        if followup_analysis is not None
        else None
    )

    structured = compare_analyses(
        baseline_scan_id=str(baseline.id),
        followup_scan_id=str(followup.id),
        baseline_analysis=baseline_snapshot,
        followup_analysis=followup_snapshot,
        detection_threshold=settings.COMPARISON_DETECTION_THRESHOLD,
        meaningful_change_threshold=settings.COMPARISON_MEANINGFUL_CHANGE_THRESHOLD,
    )

    time_span_label = None
    if baseline.created_at and followup.created_at:
        delta = followup.created_at - baseline.created_at
        days = abs(delta.days)
        if days == 0:
            time_span_label = "Same upload date"
        elif delta.total_seconds() < 0:
            time_span_label = f"{days} day(s) apart (baseline uploaded after follow-up)"
        else:
            time_span_label = f"{days} day(s) apart"

    summary = structured.comparison_summary
    categories = [baseline.scan_category, followup.scan_category]
    if all(categories) and categories[0] != categories[1]:
        summary = (
            f"The scans have different categories ({categories[0]} vs {categories[1]}); "
            f"interpret comparisons cautiously. {summary}"
        )

    historical_findings: list[str] = []
    for label, scan, analysis in (
        ("Baseline", baseline, baseline_analysis),
        ("Follow-up", followup, followup_analysis),
    ):
        if not analysis or analysis.status != "completed":
            continue
        details = []
        if analysis.predicted_class:
            confidence = (
                f" ({analysis.confidence:.2f})"
                if analysis.confidence is not None
                else ""
            )
            details.append(f"Highest-scoring label: {analysis.predicted_class}{confidence}")
        if analysis.findings:
            details.append(analysis.findings)
        if details:
            historical_findings.append(
                f"{label} AI ({scan.scan_category or 'unknown'}, upload date {scan.created_at.date().isoformat()}): "
                + " ".join(details)
            )

    return ScanComparisonResponse(
        previousScan=_comparison_scan(baseline, baseline_analysis),
        currentScan=_comparison_scan(followup, followup_analysis),
        comparisonSummary=summary,
        timeSpanLabel=time_span_label,
        historicalFindings=historical_findings,
        comparisonStatus=structured.comparison_status,
        statusMessage=structured.status_message,
        detectionThreshold=structured.detection_threshold,
        meaningfulChangeThreshold=structured.meaningful_change_threshold,
        modelIdentifier=structured.model_identifier,
        modelVersion=structured.model_version,
        disclaimer=structured.disclaimer,
        imageComparison=ImageComparisonStatusResponse(
            performed=structured.image_comparison_performed,
            method="side_by_side_visual_only",
            reason=structured.image_comparison_reason,
        ),
        allPathologies=[_to_pathology_response(item) for item in structured.all_pathologies],
        improvedFindings=[_to_pathology_response(item) for item in structured.improved_findings],
        newFindings=[_to_pathology_response(item) for item in structured.new_findings],
        persistentFindings=[_to_pathology_response(item) for item in structured.persistent_findings],
        worsenedFindings=[_to_pathology_response(item) for item in structured.worsened_findings],
        noLongerDetectedFindings=[
            _to_pathology_response(item) for item in structured.no_longer_detected_findings
        ],
        missingPathologies=structured.missing_pathologies,
    )


@router.get(
    "/patient/scans",
    response_model=list[ScanResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_patient_scans(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List the authenticated patient's scans."""
    result = await db.execute(
        select(Scan)
        .where(Scan.patient_id == current_user.id)
        .order_by(Scan.created_at.desc())
    )
    return [_scan_to_response(scan) for scan in result.scalars().all()]


@router.get(
    "/patient/scans/{scan_id}",
    response_model=ScanResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_patient_scan(
    scan_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve one of the authenticated patient's scans."""
    return _scan_to_response(
        await _patient_scan_or_404(db, scan_id, current_user.id)
    )


@router.get(
    "/patient/scans/{scan_id}/view",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def view_patient_scan(
    scan_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Securely view a scan (processed preview when available)."""
    scan = await _patient_scan_or_404(db, scan_id, current_user.id)
    data, media_type = _scan_response_bytes(scan, prefer_processed=True)
    return Response(content=data, media_type=media_type)


@router.get(
    "/patient/scans/{scan_id}/download",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def download_patient_scan(
    scan_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Download the original scan owned by the authenticated patient."""
    scan = await _patient_scan_or_404(db, scan_id, current_user.id)
    data, media_type = _scan_response_bytes(scan, prefer_processed=False)
    safe_name = (scan.original_filename or "scan").replace('"', "")
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


def _delete_scan_storage_files(storage_keys: list[str]) -> None:
    """Remove stored files for a deleted scan. Best-effort: ignore missing, invalid, or external keys."""
    storage = get_storage()
    for key in storage_keys:
        if not key or key.startswith(("http://", "https://")):
            continue
        try:
            storage.delete(key)
        except (StorageError, OSError):
            pass


@router.delete(
    "/patient/scans/{scan_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def delete_patient_scan(
    scan_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Delete an uploaded X-ray scan owned by the authenticated patient.

    Removes only the scan, its dependent AI analysis, review requests,
    doctor assessments, and stored image/processed/local-heatmap files.
    Generated reports, OCR results, cases, medical reports, and all
    unrelated patient/doctor records are preserved.
    """
    scan = await _patient_scan_or_404(db, scan_id, current_user.id)

    analysis_result = await db.execute(
        select(AIAnalysis).where(AIAnalysis.scan_id == scan.id)
    )
    analysis = analysis_result.scalar_one_or_none()

    storage_keys = [scan.storage_key]
    if scan.processed_storage_key:
        storage_keys.append(scan.processed_storage_key)
    if analysis and analysis.heatmap_storage_key:
        storage_keys.append(analysis.heatmap_storage_key)

    await db.delete(scan)
    await db.commit()
    _delete_scan_storage_files(storage_keys)
    return {"message": "Scan deleted successfully."}


@router.get(
    "/doctor/scans",
    response_model=list[ScanResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def list_doctor_scans(
    patientId: Optional[UUID] = Query(None),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List scans for an authorized patient, or all scans for authorized patients."""
    if patientId is not None:
        patient = await _get_patient_or_404(db, patientId)
        if not await _doctor_can_access_patient(db, current_user.id, patient.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access this patient's scans.",
            )
        scoped_patient_ids = [patient.id]
    else:
        appointment_patients = await db.execute(
            select(Appointment.patient_id)
            .where(
                Appointment.doctor_id == current_user.id,
                Appointment.status != "cancelled",
            )
            .distinct()
        )
        case_patients = await db.execute(
            select(Case.patient_id)
            .where(Case.doctor_id == current_user.id)
            .distinct()
        )
        scoped_patient_ids = list(
            {row[0] for row in appointment_patients.all()}
            | {row[0] for row in case_patients.all()}
        )
        if not scoped_patient_ids:
            return []

    result = await db.execute(
        select(Scan)
        .where(Scan.patient_id.in_(scoped_patient_ids))
        .order_by(Scan.created_at.desc())
    )
    return [_scan_to_response(scan, prefix="/doctor") for scan in result.scalars().all()]


@router.get(
    "/doctor/scans/{scan_id}",
    response_model=ScanResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_doctor_scan(
    scan_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a scan for a patient the doctor is authorized to treat."""
    return _scan_to_response(
        await _doctor_scan_or_404(db, scan_id, current_user.id),
        prefix="/doctor",
    )


@router.get(
    "/doctor/scans/{scan_id}/view",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def view_doctor_scan(
    scan_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Securely view an authorized scan (processed preview when available)."""
    scan = await _doctor_scan_or_404(db, scan_id, current_user.id)
    data, media_type = _scan_response_bytes(scan, prefer_processed=True)
    return Response(content=data, media_type=media_type)


@router.get(
    "/doctor/scans/{scan_id}/download",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def download_doctor_scan(
    scan_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Download the original scan for an authorized patient."""
    scan = await _doctor_scan_or_404(db, scan_id, current_user.id)
    data, media_type = _scan_response_bytes(scan, prefer_processed=False)
    safe_name = (scan.original_filename or "scan").replace('"', "")
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )