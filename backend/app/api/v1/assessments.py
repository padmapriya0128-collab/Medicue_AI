from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.api.v1.scans import _doctor_scan_or_404
from app.core.database import get_db
from app.models.user import DoctorAssessment, User
from app.schemas.auth import (
    DoctorAssessmentCreateRequest,
    DoctorAssessmentResponse,
    ErrorResponse,
)

router = APIRouter()


async def _get_assessment_or_404(
    db: AsyncSession,
    scan_id: UUID,
    doctor_id: UUID,
) -> DoctorAssessment:
    result = await db.execute(
        select(DoctorAssessment).where(
            DoctorAssessment.scan_id == scan_id,
            DoctorAssessment.doctor_id == doctor_id,
        )
    )
    assessment = result.scalar_one_or_none()
    if not assessment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor assessment not found.",
        )
    return assessment


def _assessment_to_response(assessment: DoctorAssessment) -> DoctorAssessmentResponse:
    return DoctorAssessmentResponse(
        id=str(assessment.id),
        doctorId=str(assessment.doctor_id),
        patientId=str(assessment.patient_id),
        scanId=str(assessment.scan_id),
        findings=assessment.findings,
        observations=assessment.observations,
        notes=assessment.notes,
        createdAt=assessment.created_at.isoformat(),
        updatedAt=assessment.updated_at.isoformat(),
    )


@router.get(
    "/doctor/scans/{scan_id}/assessment",
    response_model=DoctorAssessmentResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_doctor_assessment(
    scan_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve the authenticated doctor's assessment for an authorized scan."""
    scan = await _doctor_scan_or_404(db, scan_id, current_user.id)
    assessment = await db.execute(
        select(DoctorAssessment).where(
            DoctorAssessment.scan_id == scan.id,
            DoctorAssessment.doctor_id == current_user.id,
        )
    )
    entity = assessment.scalar_one_or_none()
    if not entity:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor assessment not found.",
        )
    return _assessment_to_response(entity)


@router.put(
    "/doctor/scans/{scan_id}/assessment",
    response_model=DoctorAssessmentResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def save_doctor_assessment(
    scan_id: UUID,
    request: DoctorAssessmentCreateRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Create or update the authenticated doctor's assessment for an authorized scan."""
    scan = await _doctor_scan_or_404(db, scan_id, current_user.id)

    result = await db.execute(
        select(DoctorAssessment).where(
            DoctorAssessment.scan_id == scan.id,
            DoctorAssessment.doctor_id == current_user.id,
        )
    )
    assessment = result.scalar_one_or_none()

    if assessment is None:
        assessment = DoctorAssessment(
            doctor_id=current_user.id,
            patient_id=scan.patient_id,
            scan_id=scan.id,
            findings=request.findings,
            observations=request.observations,
            notes=request.notes,
        )
        db.add(assessment)
    else:
        assessment.findings = request.findings
        assessment.observations = request.observations
        assessment.notes = request.notes

    await db.commit()
    await db.refresh(assessment)
    return _assessment_to_response(assessment)