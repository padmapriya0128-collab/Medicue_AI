from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload
from datetime import datetime, timezone, time
import uuid

from app.core.database import get_db
from app.api.deps import get_current_user, require_role
from app.api.v1.medical_records import (
    _generated_report_to_detail_response,
    _report_to_response,
    sync_case_report,
)
from app.api.v1.scans import _scan_to_response
from app.models.user import (
    AIAnalysis,
    Appointment,
    Case,
    DoctorSchedule,
    GeneratedReport,
    MedicalReport,
    Scan,
    User,
)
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

from app.services.storage import StorageError, get_storage
from app.services.scheduling import (
    IST,
    appointment_date_to_ist_date,
    compute_doctor_available_slots,
    now_ist,
    parse_appointment_date_ist,
    serialize_utc_iso,
)

router = APIRouter()


async def _is_slot_in_schedule(
    db: AsyncSession,
    doctor_id: uuid.UUID,
    appointment_date: datetime,
    time_slot: str,
    consultation_type: str | None = None,
) -> bool:
    """Validate slot against real doctor schedule, breaks, exceptions, consultation type, and IST time."""
    target_date = appointment_date_to_ist_date(appointment_date)
    slots, has_schedule, _ = await compute_doctor_available_slots(
        db,
        doctor_id,
        target_date,
        consultation_type=consultation_type,
    )
    return has_schedule and time_slot in slots


def _appointment_to_patient_response(appt: Appointment, doctor: User) -> PatientAppointmentResponse:
    attached = appt.attached_scan
    return PatientAppointmentResponse(
        id=str(appt.id),
        doctorId=str(doctor.id),
        doctorName=doctor.full_name,
        specialty=doctor.doctor_profile.specialty if doctor.doctor_profile else "",
        date=serialize_utc_iso(appt.appointment_date),
        timeSlot=appt.time_slot,
        consultationType=appt.consultation_type,
        status=appt.status,
        locationOrLink=None,
        reasonForVisit=appt.reason_for_visit,
        attachedScanId=str(attached.id) if attached else None,
        attachedScanTitle=attached.title if attached else None,
    )


def _attached_scan_file_available(scan: Scan) -> bool:
    storage = get_storage()
    for key in (scan.processed_storage_key, scan.storage_key):
        if not key or key.startswith(("http://", "https://")):
            continue
        try:
            if storage.path(key).is_file():
                return True
        except StorageError:
            continue
    return False


def _appointment_to_doctor_response(
    appt: Appointment,
    patient: User,
    *,
    attached_analysis: AIAnalysis | None = None,
) -> DoctorAppointmentItemResponse:
    attached = appt.attached_scan
    return DoctorAppointmentItemResponse(
        id=str(appt.id),
        patientName=patient.full_name,
        patientId=str(patient.id),
        date=serialize_utc_iso(appt.appointment_date),
        timeSlot=appt.time_slot,
        consultationType=appt.consultation_type,
        status=appt.status,
        reasonForVisit=appt.reason_for_visit,
        attachedScanId=str(attached.id) if attached else None,
        attachedScanTitle=attached.title if attached else None,
        attachedScanCategory=attached.scan_category if attached else None,
        attachedScanUploadedAt=attached.created_at.isoformat() if attached else None,
        attachedScanImageUrl=f"/doctor/scans/{attached.id}/view" if attached else None,
        attachedScanImageAvailable=_attached_scan_file_available(attached) if attached else None,
        attachedScanAiStatus=attached_analysis.status if attached_analysis else None,
        attachedScanTopFinding=(
            attached_analysis.predicted_class
            if attached_analysis and attached_analysis.status == "completed"
            else None
        ),
        attachedScanAiConfidence=(
            float(attached_analysis.confidence)
            if attached_analysis
            and attached_analysis.status == "completed"
            and attached_analysis.confidence is not None
            else None
        ),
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


def _case_to_detail_response(
    case: Case,
    *,
    ai_findings: list[dict] | None = None,
    previous_scans: list | None = None,
    previous_reports: list | None = None,
) -> DoctorCaseDetailResponse:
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
        aiFindings=ai_findings or [],
        previousScans=previous_scans or [],
        previousReports=previous_reports or [],
        doctorNotes=case.doctor_notes,
        doctorFindings=case.doctor_findings,
        doctorObservations=case.doctor_observations,
        verifiedAt=case.verified_at.isoformat() if case.verified_at else None,
        digitalSignatureId=case.digital_signature_id,
        signedOffById=str(case.signed_off_by_id) if case.signed_off_by_id else None,
        signedOffAt=case.signed_off_at.isoformat() if case.signed_off_at else None,
    )


# ---- Patient Appointment Booking ----

def _parse_appointment_date(raw_date: str) -> datetime:
    """Parse an ISO date or datetime string into timezone-aware UTC anchored to Asia/Kolkata."""
    return parse_appointment_date_ist(raw_date)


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
    # Validate the doctor ID and existence
    try:
        doctor_uuid = uuid.UUID(request.doctorId)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found.",
        )

    result = await db.execute(select(User).where(User.id == doctor_uuid))
    doctor = result.scalar_one_or_none()
    if not doctor or doctor.role != "doctor":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found.",
        )

    # Parse and validate appointment date (supports date-only YYYY-MM-DD and full ISO strings)
    try:
        appointment_date = _parse_appointment_date(request.appointmentDate)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid appointment date format.",
        )

    if appointment_date_to_ist_date(appointment_date) < now_ist().date():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appointment date must be today or in the future.",
        )

    # Check for scheduling conflict first (returns 409 for already-booked slots)
    target_date = appointment_date_to_ist_date(appointment_date)
    existing_res = await db.execute(
        select(Appointment).where(
            and_(
                Appointment.doctor_id == doctor.id,
                Appointment.time_slot == request.timeSlot,
                Appointment.status.in_(["pending", "confirmed", "rescheduled"]),
            )
        )
    )
    if any(
        appointment_date_to_ist_date(a.appointment_date) == target_date
        for a in existing_res.scalars().all()
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This time slot is already booked for the selected doctor.",
        )

    # Validate the time slot against schedule, breaks, exceptions, consultation type, and IST time
    if not await _is_slot_in_schedule(
        db,
        doctor.id,
        appointment_date,
        request.timeSlot,
        consultation_type=request.consultationType,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected time slot is not available for this doctor on the chosen date.",
        )

    # Optional pre-consultation X-ray attachment validation (never duplicate scan)
    attached_scan_uuid: uuid.UUID | None = None
    if request.attachedScanId:
        try:
            candidate_scan_id = uuid.UUID(request.attachedScanId)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid attached scan identifier.",
            )
        scan_result = await db.execute(
            select(Scan).where(
                Scan.id == candidate_scan_id,
                Scan.patient_id == current_user.id,
            )
        )
        attached_scan = scan_result.scalar_one_or_none()
        if attached_scan is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attached scan not found or does not belong to you.",
            )
        attached_scan_uuid = attached_scan.id

    # Create appointment
    appointment = Appointment(
        id=uuid.uuid4(),
        patient_id=current_user.id,
        doctor_id=doctor.id,
        appointment_date=appointment_date,
        time_slot=request.timeSlot,
        consultation_type=request.consultationType,
        reason_for_visit=request.reasonForVisit,
        attached_scan_id=attached_scan_uuid,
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
        .options(
            selectinload(Appointment.patient),
            selectinload(Appointment.doctor).selectinload(User.doctor_profile),
            selectinload(Appointment.attached_scan),
        )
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
        .options(
            selectinload(Appointment.patient),
            selectinload(Appointment.attached_scan),
        )
        .where(Appointment.doctor_id == current_user.id)
    )
    appointments = result.scalars().all()

    attached_scan_ids = [
        appt.attached_scan_id for appt in appointments if appt.attached_scan_id is not None
    ]
    analyses_by_scan_id: dict[uuid.UUID, AIAnalysis] = {}
    if attached_scan_ids:
        analysis_res = await db.execute(
            select(AIAnalysis)
            .where(AIAnalysis.scan_id.in_(attached_scan_ids))
            .order_by(AIAnalysis.created_at.desc())
        )
        for analysis in analysis_res.scalars().all():
            if analysis.scan_id not in analyses_by_scan_id:
                analyses_by_scan_id[analysis.scan_id] = analysis

    responses = []
    for appt in appointments:
        analysis = (
            analyses_by_scan_id.get(appt.attached_scan_id)
            if appt.attached_scan_id is not None
            else None
        )
        responses.append(
            _appointment_to_doctor_response(
                appt, appt.patient, attached_analysis=analysis
            )
        )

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
    try:
        appointment_uuid = uuid.UUID(appointment_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found or does not belong to you.",
        )

    result = await db.execute(
        select(Appointment).where(
            and_(
                Appointment.id == appointment_uuid,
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
        if appointment.status == "confirmed":
            return {"message": "Appointment is already confirmed."}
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
            new_date = _parse_appointment_date(request.newDate)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid newDate format.",
            )
        if new_date.date() < datetime.now(timezone.utc).date():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New appointment date must be today or in the future.",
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
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported appointment action.",
        )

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

    # Load real stored AI findings (never fabricated)
    ai_findings: list[dict] = []
    if case.scan_id:
        try:
            case_scan_uuid = uuid.UUID(case.scan_id)
        except ValueError:
            case_scan_uuid = None
        if case_scan_uuid is not None:
            analysis_res = await db.execute(
                select(AIAnalysis)
                .where(
                    AIAnalysis.scan_id == case_scan_uuid,
                    AIAnalysis.patient_id == case.patient_id,
                )
                .order_by(AIAnalysis.created_at.desc())
                .limit(1)
            )
            analysis = analysis_res.scalar_one_or_none()
            if analysis and analysis.status == "completed":
                confidence_values = analysis.confidence_values or {}
                if isinstance(confidence_values, dict):
                    for label, score in confidence_values.items():
                        if isinstance(score, (int, float)):
                            ai_findings.append(
                                {
                                    "label": str(label),
                                    "description": f"{float(score) * 100:.1f}%",
                                    "severity": "info",
                                }
                            )
    if not ai_findings and case.ai_findings:
        if isinstance(case.ai_findings, list):
            for item in case.ai_findings:
                if isinstance(item, dict):
                    ai_findings.append(item)
                else:
                    ai_findings.append({"label": "AI Finding", "description": str(item), "severity": "info"})
        elif isinstance(case.ai_findings, str) and case.ai_findings.strip():
            ai_findings.append({"label": "AI Finding", "description": case.ai_findings, "severity": "info"})

    # Load patient's real uploaded scans
    scans_res = await db.execute(
        select(Scan)
        .where(Scan.patient_id == case.patient_id)
        .order_by(Scan.created_at.desc())
    )
    previous_scans = [
        _scan_to_response(scan, prefix="/doctor")
        for scan in scans_res.scalars().all()
    ]

    # Load patient's real legacy MedicalReports + GeneratedReports
    reports_by_id: dict[str, object] = {}
    legacy_res = await db.execute(
        select(MedicalReport)
        .options(selectinload(MedicalReport.verified_by))
        .where(MedicalReport.patient_id == case.patient_id)
        .order_by(MedicalReport.created_at.desc())
    )
    for report in legacy_res.scalars().all():
        resp = _report_to_response(report)
        reports_by_id[resp.id] = resp

    gen_res = await db.execute(
        select(GeneratedReport)
        .where(GeneratedReport.patient_id == case.patient_id)
        .order_by(GeneratedReport.created_at.desc())
    )
    for gen_report in gen_res.scalars().all():
        gid = str(gen_report.id)
        if gid not in reports_by_id:
            reports_by_id[gid] = await _generated_report_to_detail_response(
                db, gen_report, prefix="/doctor"
            )

    previous_reports = sorted(
        reports_by_id.values(),
        key=lambda r: r.createdAt,
        reverse=True,
    )

    return _case_to_detail_response(
        case,
        ai_findings=ai_findings,
        previous_scans=previous_scans,
        previous_reports=previous_reports,
    )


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

    is_draft_save = (
        request.status == case.status
        and case.status in ("pending_review", "in_review", "needs_info")
    )
    if not is_draft_save and request.status not in ALLOWED_CASE_TRANSITIONS.get(
        case.status, set()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot change case status from '{case.status}' to "
                f"'{request.status}'."
            ),
        )

    if not is_draft_save:
        case.status = request.status
    case.doctor_findings = (
        request.findings if request.findings is not None else case.doctor_findings
    )
    case.doctor_observations = (
        request.observations
        if request.observations is not None
        else case.doctor_observations
    )
    case.doctor_notes = (
        request.doctorNotes if request.doctorNotes is not None else case.doctor_notes
    )

    if request.status == "verified":
        signed_off_at = datetime.now(timezone.utc)
        case.verified_at = signed_off_at
        case.signed_off_by_id = current_user.id
        case.signed_off_at = signed_off_at
        await sync_case_report(db, case)

    await db.commit()

    return {"message": f"Case status updated to {request.status}."}