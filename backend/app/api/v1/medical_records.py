import json
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.models.user import (
    User,
    MedicalRecord,
    MedicalReport,
    Case,
    Appointment,
)
from app.schemas.auth import (
    MedicalRecordCreateRequest,
    MedicalRecordUpdateRequest,
    MedicalRecordResponse,
    MedicalReportResponse,
    ErrorResponse,
)

router = APIRouter()


def _record_to_response(record: MedicalRecord) -> MedicalRecordResponse:
    return MedicalRecordResponse(
        id=str(record.id),
        recordType=record.record_type,
        title=record.title,
        description=record.description,
        recordedAt=record.recorded_at.isoformat(),
        doctorId=str(record.doctor_id) if record.doctor_id else None,
        createdAt=record.created_at.isoformat(),
        updatedAt=record.updated_at.isoformat(),
    )


def _parse_key_findings(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return [value] if value.strip() else []
    if isinstance(value, dict):
        for key in ("findings", "keyFindings", "items"):
            if key in value:
                return _parse_key_findings(value[key])
        return [str(value)] if str(value).strip() else []
    if isinstance(value, list):
        findings = []
        for item in value:
            if isinstance(item, dict):
                label = item.get("label") or item.get("title") or ""
                description = item.get("description") or item.get("value") or ""
                text = f"{label}: {description}".strip(": ")
                findings.append(text or str(item))
            else:
                findings.append(str(item))
        return findings
    return [str(value)] if str(value).strip() else []


def _report_to_response(report: MedicalReport) -> MedicalReportResponse:
    return MedicalReportResponse(
        id=str(report.id),
        title=report.title,
        sourceType=report.source_type,
        createdAt=report.created_at.isoformat(),
        status=report.status,
        scanId=report.scan_id,
        summary=report.summary,
        keyFindings=_parse_key_findings(report.key_findings),
        doctorNotes=report.doctor_notes,
        verifiedBy=report.verified_by.full_name if report.verified_by else None,
        verifiedAt=report.verified_at.isoformat() if report.verified_at else None,
        medicalRecordId=str(report.medical_record_id) if report.medical_record_id else None,
        caseId=str(report.case_id) if report.case_id else None,
    )


async def _doctor_can_access_patient(
    db: AsyncSession, doctor_id: UUID, patient_id: UUID
) -> bool:
    appointment = await db.execute(
        select(Appointment.id).where(
            Appointment.doctor_id == doctor_id,
            Appointment.patient_id == patient_id,
            Appointment.status != "cancelled",
        ).limit(1)
    )
    if appointment.first() is not None:
        return True

    case = await db.execute(
        select(Case.id).where(
            Case.doctor_id == doctor_id,
            Case.patient_id == patient_id,
        ).limit(1)
    )
    return case.first() is not None


async def _get_patient_or_404(db: AsyncSession, patient_id: UUID) -> User:
    result = await db.execute(select(User).where(User.id == patient_id))
    patient = result.scalar_one_or_none()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found.",
        )
    return patient


async def _get_report_or_404(
    db: AsyncSession, report_id: UUID, patient_id: UUID
) -> MedicalReport:
    result = await db.execute(
        select(MedicalReport)
        .options(selectinload(MedicalReport.verified_by))
        .where(
            MedicalReport.id == report_id,
            MedicalReport.patient_id == patient_id,
        )
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medical report not found.",
        )
    return report


async def sync_case_report(db: AsyncSession, case: Case) -> None:
    """Create or refresh a doctor-verified report from a verified case."""
    if case.status != "verified" or case.doctor_id is None:
        return

    result = await db.execute(
        select(MedicalReport).where(MedicalReport.case_id == case.id).limit(1)
    )
    report = result.scalar_one_or_none()

    if report is None:
        report = MedicalReport(
            patient_id=case.patient_id,
            case_id=case.id,
            scan_id=case.scan_id,
            title=case.scan_title,
            source_type="doctor_verified",
            status="verified",
            verified_by_id=case.doctor_id,
            verified_at=case.verified_at or datetime.now(timezone.utc),
        )
        db.add(report)

    report.summary = case.doctor_observations or case.doctor_notes
    report.doctor_notes = case.doctor_notes
    report.key_findings = _parse_key_findings(
        case.doctor_findings or case.ai_findings
    )
    report.verified_by_id = case.signed_off_by_id or case.doctor_id
    report.verified_at = (
        case.signed_off_at
        or case.verified_at
        or datetime.now(timezone.utc)
    )


@router.post(
    "/patient/records",
    response_model=MedicalRecordResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def create_medical_record(
    request: MedicalRecordCreateRequest,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Create a medical record owned by the authenticated patient."""
    doctor_id = request.doctorId
    if doctor_id is not None:
        result = await db.execute(select(User).where(User.id == doctor_id))
        doctor = result.scalar_one_or_none()
        if not doctor or doctor.role != "doctor" or not doctor.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor not found.",
            )

    record = MedicalRecord(
        patient_id=current_user.id,
        doctor_id=doctor_id,
        record_type=request.recordType,
        title=request.title,
        description=request.description,
        recorded_at=request.recordedAt,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return _record_to_response(record)


@router.get(
    "/patient/records",
    response_model=list[MedicalRecordResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_medical_records(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List the authenticated patient's medical records."""
    result = await db.execute(
        select(MedicalRecord)
        .where(MedicalRecord.patient_id == current_user.id)
        .order_by(MedicalRecord.recorded_at.desc())
    )
    return [_record_to_response(record) for record in result.scalars().all()]


@router.get(
    "/patient/records/{record_id}",
    response_model=MedicalRecordResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_medical_record(
    record_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve one of the authenticated patient's medical records."""
    result = await db.execute(
        select(MedicalRecord).where(
            MedicalRecord.id == record_id,
            MedicalRecord.patient_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medical record not found.",
        )
    return _record_to_response(record)


@router.put(
    "/patient/records/{record_id}",
    response_model=MedicalRecordResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def update_medical_record(
    record_id: UUID,
    request: MedicalRecordUpdateRequest,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Update the authenticated patient's own medical record."""
    result = await db.execute(
        select(MedicalRecord).where(
            MedicalRecord.id == record_id,
            MedicalRecord.patient_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medical record not found.",
        )

    data = request.model_dump(exclude_unset=True)
    if "doctorId" in data:
        doctor_id = data["doctorId"]
        if doctor_id is not None:
            result = await db.execute(select(User).where(User.id == doctor_id))
            doctor = result.scalar_one_or_none()
            if not doctor or doctor.role != "doctor" or not doctor.is_active:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Doctor not found.",
                )
        record.doctor_id = doctor_id
    if "recordType" in data:
        record.record_type = data["recordType"]
    if "title" in data:
        record.title = data["title"]
    if "description" in data:
        record.description = data["description"]
    if "recordedAt" in data:
        record.recorded_at = data["recordedAt"]

    await db.commit()
    await db.refresh(record)
    return _record_to_response(record)


@router.delete(
    "/patient/records/{record_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def delete_medical_record(
    record_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Delete the authenticated patient's own medical record."""
    result = await db.execute(
        select(MedicalRecord).where(
            MedicalRecord.id == record_id,
            MedicalRecord.patient_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medical record not found.",
        )
    await db.delete(record)
    await db.commit()
    return {"message": "Medical record deleted successfully."}


@router.get(
    "/patient/reports",
    response_model=list[MedicalReportResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_patient_reports(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List the authenticated patient's medical reports."""
    result = await db.execute(
        select(MedicalReport)
        .options(selectinload(MedicalReport.verified_by))
        .where(MedicalReport.patient_id == current_user.id)
        .order_by(MedicalReport.created_at.desc())
    )
    return [_report_to_response(report) for report in result.scalars().all()]


@router.get(
    "/patient/reports/{report_id}",
    response_model=MedicalReportResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_patient_report(
    report_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve one of the authenticated patient's medical reports."""
    return _report_to_response(
        await _get_report_or_404(db, report_id, current_user.id)
    )


@router.get(
    "/doctor/records",
    response_model=list[MedicalRecordResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def list_doctor_records(
    patientId: UUID = Query(...),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List medical records for a patient the doctor is authorized to treat."""
    patient = await _get_patient_or_404(db, patientId)
    if not await _doctor_can_access_patient(db, current_user.id, patient.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this patient's medical records.",
        )

    result = await db.execute(
        select(MedicalRecord)
        .where(MedicalRecord.patient_id == patient.id)
        .order_by(MedicalRecord.recorded_at.desc())
    )
    return [_record_to_response(record) for record in result.scalars().all()]


@router.get(
    "/doctor/records/{record_id}",
    response_model=MedicalRecordResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_doctor_record(
    record_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a medical record for a patient the doctor is authorized to treat."""
    result = await db.execute(
        select(MedicalRecord).where(MedicalRecord.id == record_id)
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medical record not found.",
        )
    if not await _doctor_can_access_patient(db, current_user.id, record.patient_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this medical record.",
        )
    return _record_to_response(record)


@router.get(
    "/doctor/reports",
    response_model=list[MedicalReportResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def list_doctor_reports(
    patientId: UUID = Query(...),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List reports for a patient the doctor is authorized to treat."""
    patient = await _get_patient_or_404(db, patientId)
    if not await _doctor_can_access_patient(db, current_user.id, patient.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this patient's medical reports.",
        )

    result = await db.execute(
        select(MedicalReport)
        .options(selectinload(MedicalReport.verified_by))
        .where(MedicalReport.patient_id == patient.id)
        .order_by(MedicalReport.created_at.desc())
    )
    return [_report_to_response(report) for report in result.scalars().all()]


@router.get(
    "/doctor/reports/{report_id}",
    response_model=MedicalReportResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_doctor_report(
    report_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a report for a patient the doctor is authorized to treat."""
    result = await db.execute(
        select(MedicalReport)
        .options(selectinload(MedicalReport.verified_by))
        .where(MedicalReport.id == report_id)
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medical report not found.",
        )
    if not await _doctor_can_access_patient(db, current_user.id, report.patient_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this medical report.",
        )
    return _report_to_response(report)