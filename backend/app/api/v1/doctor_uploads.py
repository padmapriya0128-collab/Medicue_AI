import uuid
from pathlib import Path
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.api.v1.medical_records import _doctor_can_access_patient
from app.api.v1.scans import _scan_response_file, _scan_to_response
from app.core.config import settings
from app.core.database import get_db
from app.models.user import Appointment, Case, Scan, User
from app.schemas.auth import (
    DoctorPatientOption,
    ErrorResponse,
    ScanResponse,
)
from app.services.imaging import (
    UploadValidationError,
    create_processed,
    validate_upload,
)
from app.services.storage import get_storage

router = APIRouter()


def _safe_title(filename: str) -> str:
    stem = Path(filename).stem.strip()
    return (stem[:255] or "X-ray scan")


async def _doctor_can_access_scan(
    db: AsyncSession, doctor_id: UUID, scan: Scan
) -> bool:
    """A doctor may access a scan they own independently, or a scan linked
    to a patient they are authorized to treat via appointments/cases."""
    if scan.patient_id is None:
        return scan.uploaded_by_id == doctor_id
    return await _doctor_can_access_patient(db, doctor_id, scan.patient_id)


async def _doctor_accessible_scan_or_404(
    db: AsyncSession, scan_id: UUID, doctor_id: UUID
) -> Scan:
    result = await db.execute(select(Scan).where(Scan.id == scan_id))
    scan = result.scalar_one_or_none()
    if not scan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found.",
        )
    if not await _doctor_can_access_scan(db, doctor_id, scan):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this scan.",
        )
    return scan


@router.get(
    "/doctor/upload-patients",
    response_model=list[DoctorPatientOption],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_doctor_upload_patients(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List patients the doctor is authorized to treat (for Option A upload)."""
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
    patient_ids = list(
        {row[0] for row in appointment_patients.all()}
        | {row[0] for row in case_patients.all()}
    )
    if not patient_ids:
        return []

    result = await db.execute(
        select(User)
        .where(User.id.in_(patient_ids), User.role == "patient", User.is_active.is_(True))
        .order_by(User.full_name)
    )
    return [
        DoctorPatientOption(id=str(user.id), fullName=user.full_name)
        for user in result.scalars().all()
    ]


@router.post(
    "/doctor/scans/upload",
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
async def upload_doctor_scan(
    file: UploadFile = File(...),
    scanCategory: Optional[str] = Form(None),
    patientId: Optional[UUID] = Form(None),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Upload an X-ray as a doctor.

    With ``patientId`` the scan is linked to that patient (doctor must be
    authorized to treat them). Without it, the scan is an independent,
    doctor-owned upload that is not associated with any patient.
    """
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

    patient_id: Optional[UUID] = None
    if patientId is not None:
        patient = await db.get(User, patientId)
        if not patient or patient.role != "patient":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found.",
            )
        if not await _doctor_can_access_patient(db, current_user.id, patient.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to upload scans for this patient.",
            )
        patient_id = patient.id

    storage = get_storage()
    scan_id = uuid.uuid4()
    extension = Path(original_filename).suffix.lower()
    base_dir = f"doctors/{current_user.id}/scans"
    original_key = storage.save(data, base_dir, extension)

    processed_key = None
    processing_status = "processed"
    try:
        if validated.pixel_readable:
            processed_data = create_processed(data, validated.file_format)
            processed_key = storage.save(
                processed_data,
                f"doctors/{current_user.id}/processed",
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
        patient_id=patient_id,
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
    db.add(scan)
    await db.commit()
    await db.refresh(scan)
    return _scan_to_response(scan, prefix="/doctor")


@router.get(
    "/doctor/my-scans",
    response_model=list[ScanResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_doctor_independent_scans(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List the doctor's independent (no-patient) uploads."""
    result = await db.execute(
        select(Scan)
        .where(
            Scan.patient_id.is_(None),
            Scan.uploaded_by_id == current_user.id,
        )
        .order_by(Scan.created_at.desc())
    )
    return [_scan_to_response(scan, prefix="/doctor") for scan in result.scalars().all()]
