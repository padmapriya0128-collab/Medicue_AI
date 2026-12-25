from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.core.database import get_db
from app.models.user import AIAnalysis, DoctorReviewRequest, Scan, User
from app.schemas.auth import (
    DoctorReviewRequestAcceptRequest,
    DoctorReviewRequestCompleteRequest,
    DoctorReviewRequestCreateRequest,
    DoctorReviewRequestResponse,
    ErrorResponse,
)

router = APIRouter()

ACTIVE_STATUSES = ("pending", "in_review")


def _request_to_response(request: DoctorReviewRequest) -> DoctorReviewRequestResponse:
    return DoctorReviewRequestResponse(
        id=str(request.id),
        scanId=str(request.scan_id),
        analysisId=str(request.analysis_id) if request.analysis_id else None,
        patientId=str(request.patient_id),
        status=request.status,
        patientNote=request.patient_note,
        doctorId=str(request.doctor_id) if request.doctor_id else None,
        assignedAt=request.assigned_at.isoformat() if request.assigned_at else None,
        reviewedById=str(request.reviewed_by_id) if request.reviewed_by_id else None,
        reviewedAt=request.reviewed_at.isoformat() if request.reviewed_at else None,
        findings=request.findings,
        observations=request.observations,
        createdAt=request.created_at.isoformat(),
        updatedAt=request.updated_at.isoformat(),
    )


async def _get_request_or_404(
    db: AsyncSession, request_id: UUID
) -> DoctorReviewRequest:
    result = await db.execute(
        select(DoctorReviewRequest).where(DoctorReviewRequest.id == request_id)
    )
    request = result.scalar_one_or_none()
    if not request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review request not found.",
        )
    return request


# ---- Patient: Request and track doctor review ----

@router.post(
    "/patient/review-requests",
    response_model=DoctorReviewRequestResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def create_doctor_review_request(
    request: DoctorReviewRequestCreateRequest,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Request a doctor review for a scan with an existing AI analysis."""
    scan_result = await db.execute(
        select(Scan).where(
            Scan.id == request.scanId,
            Scan.patient_id == current_user.id,
        )
    )
    scan = scan_result.scalar_one_or_none()
    if not scan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found.",
        )

    analysis_result = await db.execute(
        select(AIAnalysis).where(AIAnalysis.scan_id == scan.id)
    )
    analysis = analysis_result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No AI analysis is available for this scan. Run AI analysis first.",
        )

    duplicate_result = await db.execute(
        select(DoctorReviewRequest).where(
            DoctorReviewRequest.scan_id == scan.id,
            DoctorReviewRequest.status.in_(ACTIVE_STATUSES),
        )
    )
    if duplicate_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active doctor review request already exists for this scan.",
        )

    review_request = DoctorReviewRequest(
        patient_id=current_user.id,
        scan_id=scan.id,
        analysis_id=analysis.id,
        status="pending",
        patient_note=request.patientNote,
    )
    db.add(review_request)
    await db.commit()
    await db.refresh(review_request)
    return _request_to_response(review_request)


@router.get(
    "/patient/review-requests",
    response_model=list[DoctorReviewRequestResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_patient_review_requests(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List the authenticated patient's doctor review requests."""
    result = await db.execute(
        select(DoctorReviewRequest)
        .where(DoctorReviewRequest.patient_id == current_user.id)
        .order_by(DoctorReviewRequest.created_at.desc())
    )
    return [
        _request_to_response(request)
        for request in result.scalars().all()
    ]


@router.get(
    "/patient/review-requests/{request_id}",
    response_model=DoctorReviewRequestResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_patient_review_request(
    request_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve one of the authenticated patient's review requests."""
    request = await _get_request_or_404(db, request_id)
    if request.patient_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review request not found.",
        )
    return _request_to_response(request)


@router.get(
    "/patient/scans/{scan_id}/review-request",
    response_model=Optional[DoctorReviewRequestResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_scan_review_request(
    scan_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve the latest doctor review request for a patient's scan, or null if none exists."""
    scan_result = await db.execute(
        select(Scan.id).where(
            Scan.id == scan_id,
            Scan.patient_id == current_user.id,
        )
    )
    if scan_result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found.",
        )

    result = await db.execute(
        select(DoctorReviewRequest)
        .where(
            DoctorReviewRequest.scan_id == scan_id,
            DoctorReviewRequest.patient_id == current_user.id,
        )
        .order_by(DoctorReviewRequest.created_at.desc())
        .limit(1)
    )
    request = result.scalar_one_or_none()
    if not request:
        return None
    return _request_to_response(request)


# ---- Doctor: Accept and complete review requests ----

@router.get(
    "/doctor/review-requests",
    response_model=list[DoctorReviewRequestResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_doctor_review_requests(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List review requests assigned to the doctor or awaiting assignment."""
    result = await db.execute(
        select(DoctorReviewRequest)
        .where(
            or_(
                DoctorReviewRequest.doctor_id == current_user.id,
                and_(
                    DoctorReviewRequest.doctor_id.is_(None),
                    DoctorReviewRequest.status == "pending",
                ),
            )
        )
        .order_by(DoctorReviewRequest.created_at.desc())
    )
    return [_request_to_response(request) for request in result.scalars().all()]


@router.post(
    "/doctor/review-requests/{request_id}/accept",
    response_model=DoctorReviewRequestResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def accept_doctor_review_request(
    request_id: UUID,
    _request: DoctorReviewRequestAcceptRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Accept an unassigned review request or take over your own pending request."""
    request = await _get_request_or_404(db, request_id)
    if request.status in ("completed", "cancelled"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This review request is no longer active.",
        )
    if request.doctor_id is not None and request.doctor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This review request is assigned to another doctor.",
        )

    request.doctor_id = current_user.id
    request.status = "in_review"
    request.assigned_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(request)
    return _request_to_response(request)


@router.post(
    "/doctor/review-requests/{request_id}/complete",
    response_model=DoctorReviewRequestResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def complete_doctor_review_request(
    request_id: UUID,
    request: DoctorReviewRequestCompleteRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Complete a review request with the doctor's findings and observations."""
    review_request = await _get_request_or_404(db, request_id)
    if review_request.doctor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This review request is not assigned to you.",
        )
    if review_request.status != "in_review":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Review request must be in progress before it can be completed.",
        )

    review_request.findings = request.findings
    review_request.observations = request.observations
    review_request.status = "completed"
    review_request.reviewed_by_id = current_user.id
    review_request.reviewed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(review_request)
    return _request_to_response(review_request)