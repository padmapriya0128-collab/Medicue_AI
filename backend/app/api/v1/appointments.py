from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload
from datetime import datetime, timezone
import uuid

from app.core.database import get_db
from app.api.deps import get_current_user, require_role
from app.api.v1.medical_records import sync_case_report
from app.models.user import User, Appointment, Case
from app.schemas.auth import (
    AppointmentBookingRequest,
    AppointmentBookingResponse,
    PatientAppointmentResponse,
    DoctorAppointmentItemResponse,
    DoctorAppointmentActionRequest,
    DoctorCaseSummaryResponse,
    DoctorCaseDetailResponse,
    CaseStatusUpdateRequest,
    ErrorResponse,
)

router = APIRouter()


def _appointment_to_patient_response(appt: Appointment, doctor: User) -> PatientAppointmentResponse:
    return PatientAppointmentResponse(
        id=str(appt.id),
        doctorId=str(doctor.id),
        doctorName=doctor.full_name,
        specialty=doctor.doctor_profile.specialty if doctor.doctor_profile else "",
        date=appt.appointment_date.isoformat(),
        timeSlot=appt.time_slot,
        consultationType=appt.consultation_type,
        status=appt.status,
        locationOrLink=None,
    )


def _appointment_to_doctor_response(appt: Appointment, patient: User) -> DoctorAppointmentItemResponse:
    return DoctorAppointmentItemResponse(
        id=str(appt.id),
        patientName=patient.full_name,
        patientId=str(patient.id),
        date=appt.appointment_date.isoformat(),
        timeSlot=appt.time_slot,
        consultationType=appt.consultation_type,
        status=appt.status,
        reasonForVisit=appt.reason_for_visit,
    )


def _case_to_summary_response(case: Case) -> DoctorCaseSummaryResponse:
    return DoctorCaseSummaryResponse(
        id=str(case.id),
        patientName=case.patient.full_name if case.patient else "",
        patientId=str(case.patient_id),
        scanTitle=case.scan_title,
        scanCategory=case.scan_category,
        submittedAt=case.submitted_at.isoformat(),
        status=case.status,
        priority=case.priority,
    )


def _case_to_detail_response(case: Case) -> DoctorCaseDetailResponse:
    return DoctorCaseDetailResponse(
        id=str(case.id),
        patientName=case.patient.full_name if case.patient else "",
        patientId=str(case.patient_id),
        scanTitle=case.scan_title,
        scanCategory=case.scan_category,
        submittedAt=case.submitted_at.isoformat(),
        status=case.status,
        priority=case.priority,
        scanId=case.scan_id or "",
        imageUrl=case.image_url,
        heatmapUrl=case.heatmap_url,
        imageQuality=None,
        viewType=None,
        exposure=None,
        resolution=None,
        patientNote=case.patient_note,
        aiFindings=[],
        previousScans=[],
        previousReports=[],
        doctorNotes=case.doctor_notes,
        doctorFindings=case.doctor_findings,
        doctorObservations=case.doctor_observations,
        verifiedAt=case.verified_at.isoformat() if case.verified_at else None,
        digitalSignatureId=case.digital_signature_id,
        signedOffById=str(case.signed_off_by_id) if case.signed_off_by_id else None,
        signedOffAt=case.signed_off_at.isoformat() if case.signed_off_at else None,
    )


# ---- Patient Appointment Booking ----

@router.post(
    "/patient/appointments",
    response_model=AppointmentBookingResponse,
    responses={400: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    status_code=status.HTTP_201_CREATED,
)
async def book_patient_appointment(
    request: AppointmentBookingRequest,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Book a new appointment with a doctor."""
    # Validate the doctor exists
    result = await db.execute(select(User).where(User.id == uuid.UUID(request.doctorId)))
    doctor = result.scalar_one_or_none()
    if not doctor or doctor.role != "doctor":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found.",
        )

    # Parse and validate appointment date
    try:
        appointment_date = datetime.fromisoformat(request.appointmentDate)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment date format.",
        )

    if appointment_date <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appointment date must be in the future.",
        )

    # Check for scheduling conflict (same doctor, same date, same time slot, not cancelled)
    result = await db.execute(
        select(Appointment).where(
            and_(
                Appointment.doctor_id == doctor.id,
                Appointment.appointment_date == appointment_date,
                Appointment.time_slot == request.timeSlot,
                Appointment.status != "cancelled",
            )
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This time slot is already booked for the selected doctor.",
        )

    # Create appointment
    appointment = Appointment(
        id=uuid.uuid4(),
        patient_id=current_user.id,
        doctor_id=doctor.id,
        appointment_date=appointment_date,
        time_slot=request.timeSlot,
        consultation_type=request.consultationType,
        reason_for_visit=request.reasonForVisit,
        status="pending",
    )
    db.add(appointment)
    await db.commit()

    return AppointmentBookingResponse(
        status="pending",
        message="Appointment booking request submitted successfully.",
    )


# ---- Patient Appointment List ----

@router.get(
    "/patient/appointments",
    response_model=list[PatientAppointmentResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def get_patient_appointments(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve the authenticated patient's appointments."""
    result = await db.execute(
        select(Appointment)
        .options(selectinload(Appointment.patient), selectinload(Appointment.doctor).selectinload(User.doctor_profile))
        .where(Appointment.patient_id == current_user.id)
    )
    appointments = result.scalars().all()

    responses = []
    for appt in appointments:
        responses.append(_appointment_to_patient_response(appt, appt.doctor))

    return responses


# ---- Patient Appointment Cancellation ----

@router.delete(
    "/patient/appointments/{appointment_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 400: {"model": ErrorResponse}},
)
async def cancel_patient_appointment(
    appointment_id: str,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a patient's own appointment."""
    result = await db.execute(
        select(Appointment).where(
            and_(
                Appointment.id == uuid.UUID(appointment_id),
                Appointment.patient_id == current_user.id,
            )
        )
    )
    appointment = result.scalar_one_or_none()
    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found or does not belong to you.",
        )

    if appointment.status == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appointment is already cancelled.",
        )

    appointment.status = "cancelled"
    await db.commit()

    return {"status": "ok", "message": "Appointment cancelled successfully."}


# ---- Doctor Appointment List ----

@router.get(
    "/doctor/appointments",
    response_model=list[DoctorAppointmentItemResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def get_doctor_appointments(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve all appointments for the authenticated doctor."""
    result = await db.execute(
        select(Appointment)
        .options(selectinload(Appointment.patient))
        .where(Appointment.doctor_id == current_user.id)
    )
    appointments = result.scalars().all()

    responses = []
    for appt in appointments:
        responses.append(_appointment_to_doctor_response(appt, appt.patient))

    return responses


# ---- Doctor Appointment Status Update ----

@router.patch(
    "/doctor/appointments/{appointment_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 400: {"model": ErrorResponse}},
)
async def update_doctor_appointment(
    appointment_id: str,
    request: DoctorAppointmentActionRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Update appointment status (accept, reject, reschedule)."""
    result = await db.execute(
        select(Appointment).where(
            and_(
                Appointment.id == uuid.UUID(appointment_id),
                Appointment.doctor_id == current_user.id,
            )
        )
    )
    appointment = result.scalar_one_or_none()
    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found or does not belong to you.",
        )

    if appointment.status == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot modify a cancelled appointment.",
        )

    if request.action == "accept":
        appointment.status = "confirmed"
    elif request.action == "reject":
        appointment.status = "cancelled"
    elif request.action == "reschedule":
        if not request.newDate or not request.newTimeSlot:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="newDate and newTimeSlot are required for reschedule.",
            )
        try:
            new_date = datetime.fromisoformat(request.newDate)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid newDate format.",
            )
        if new_date <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New appointment date must be in the future.",
            )
        # Check scheduling conflict for reschedule
        result2 = await db.execute(
            select(Appointment).where(
                and_(
                    Appointment.doctor_id == current_user.id,
                    Appointment.appointment_date == new_date,
                    Appointment.time_slot == request.newTimeSlot,
                    Appointment.id != appointment.id,
                    Appointment.status != "cancelled",
                )
            )
        )
        existing = result2.scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The requested new time slot is already booked.",
            )
        appointment.appointment_date = new_date
        appointment.time_slot = request.newTimeSlot
        appointment.status = "confirmed"

    await db.commit()

    return {"message": f"Appointment {request.action}ed successfully."}


# ---- Doctor Case List ----

@router.get(
    "/doctor/cases",
    response_model=list[DoctorCaseSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def get_doctor_cases(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve cases assigned to or viewable by the authenticated doctor."""
    result = await db.execute(
        select(Case)
        .options(selectinload(Case.patient))
        .where(
            (Case.doctor_id == current_user.id) | (Case.doctor_id.is_(None))
        )
    )
    cases = result.scalars().all()
    return [_case_to_summary_response(case) for case in cases]


# ---- Doctor Case Detail ----

@router.get(
    "/doctor/cases/{case_id}",
    response_model=DoctorCaseDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_doctor_case_detail(
    case_id: str,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve details of a specific case assigned to the authenticated doctor."""
    result = await db.execute(
        select(Case)
        .options(selectinload(Case.patient))
        .where(
            and_(
                Case.id == uuid.UUID(case_id),
                (Case.doctor_id == current_user.id) | (Case.doctor_id.is_(None)),
            )
        )
    )
    case = result.scalar_one_or_none()
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case not found or not assigned to you.",
        )
    return _case_to_detail_response(case)


# ---- Doctor Case Status Update ----

ALLOWED_CASE_TRANSITIONS = {
    "pending_review": {"in_review", "needs_info", "rejected", "verified"},
    "in_review": {"needs_info", "verified", "rejected"},
    "needs_info": {"in_review", "rejected"},
    "verified": set(),
    "rejected": set(),
}


@router.patch(
    "/doctor/cases/{case_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def update_case_status(
    case_id: str,
    request: CaseStatusUpdateRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Update the status of a case assigned to the authenticated doctor."""
    result = await db.execute(
        select(Case)
        .options(selectinload(Case.patient))
        .where(
            and_(
                Case.id == uuid.UUID(case_id),
                Case.doctor_id == current_user.id,
            )
        )
    )
    case = result.scalar_one_or_none()
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case not found or not assigned to you.",
        )

    if request.status not in ALLOWED_CASE_TRANSITIONS.get(case.status, set()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot change case status from '{case.status}' to "
                f"'{request.status}'."
            ),
        )

    case.status = request.status
    case.doctor_findings = request.findings or case.doctor_findings
    case.doctor_observations = (
        request.observations or case.doctor_observations
    )
    case.doctor_notes = request.doctorNotes or case.doctor_notes

    if request.status == "verified":
        signed_off_at = datetime.now(timezone.utc)
        case.verified_at = signed_off_at
        case.signed_off_by_id = current_user.id
        case.signed_off_at = signed_off_at
        await sync_case_report(db, case)

    await db.commit()

    return {"message": f"Case status updated to {request.status}."}