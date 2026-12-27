from datetime import date as date_type, datetime, time, timezone
from typing import Optional
import uuid
from uuid import UUID

from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.services.scheduling import serialize_utc_iso
from app.api.deps import get_current_user, require_role
from app.api.v1.medical_records import (
    _generated_report_to_detail_response,
    _report_to_response,
)
from app.api.v1.scans import _scan_to_response
from app.models.user import (
    User,
    PatientProfile,
    DoctorProfile,
    DoctorSchedule,
    DoctorScheduleException,
    Appointment,
    Case,
    GeneratedReport,
    MedicalReport,
    Scan,
)
from app.schemas.auth import (
    PatientProfileRequest,
    PatientProfileResponse,
    PatientDashboardResponse,
    PatientAppointmentResponse,
    DoctorProfileRequest,
    DoctorProfileResponse,
    DoctorDashboardResponse,
    DoctorAppointmentItemResponse,
    DoctorCaseSummaryResponse,
    DoctorSummaryResponse,
    DoctorProfileDetailResponse,
    DoctorScheduleCreateRequest,
    DoctorScheduleBulkCreateRequest,
    DoctorScheduleBulkDayResult,
    DoctorScheduleBulkCreateResponse,
    DoctorScheduleUpdateRequest,
    DoctorScheduleResponse,
    DoctorScheduleExceptionCreateRequest,
    DoctorScheduleExceptionResponse,
    DoctorAvailabilityResponse,
    ErrorResponse,
)

router = APIRouter()


def _user_to_patient_profile_response(user: User) -> PatientProfileResponse:
    return PatientProfileResponse(
        id=str(user.id),
        fullName=user.full_name,
        email=user.email,
        phone=user.phone or "",
        role=user.role,
        dateOfBirth=None,
        gender=None,
        address=None,
    )


def _doctor_profile_to_response(user: User, profile: DoctorProfile) -> DoctorProfileResponse:
    return DoctorProfileResponse(
        id=str(user.id),
        fullName=user.full_name,
        email=user.email,
        phone=user.phone or "",
        specialty=profile.specialty,
        qualifications=profile.qualifications or "",
        experienceYears=profile.experience_years or 0,
        clinicOrHospital=profile.clinic_or_hospital or "",
        location=profile.location or "",
        registrationNumber=profile.registration_number,
        bio=profile.bio,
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


def _appointment_to_doctor_response(appt: Appointment, patient: User) -> DoctorAppointmentItemResponse:
    return DoctorAppointmentItemResponse(
        id=str(appt.id),
        patientName=patient.full_name,
        patientId=str(patient.id),
        date=serialize_utc_iso(appt.appointment_date),
        timeSlot=appt.time_slot,
        consultationType=appt.consultation_type,
        status=appt.status,
        reasonForVisit=appt.reason_for_visit,
    )


@router.get(
    "/patient/profile",
    response_model=PatientProfileResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def get_patient_profile(
    current_user: User = Depends(require_role(["patient"])),
):
    """Retrieve the authenticated patient's profile."""
    return _user_to_patient_profile_response(current_user)


@router.put(
    "/patient/profile",
    response_model=dict,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def update_patient_profile(
    request: PatientProfileRequest,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Update the authenticated patient's profile information."""
    current_user.full_name = request.fullName
    current_user.email = request.email
    current_user.phone = request.phone

    await db.commit()
    await db.refresh(current_user)

    return {"message": "Patient profile updated successfully."}


@router.get(
    "/patient/dashboard",
    response_model=PatientDashboardResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def get_patient_dashboard(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve patient dashboard data with profile and real appointments."""
    result = await db.execute(
        select(Appointment)
        .options(selectinload(Appointment.doctor).selectinload(User.doctor_profile))
        .where(Appointment.patient_id == current_user.id)
    )
    appointments = result.scalars().all()

    appt_responses = []
    for appt in appointments:
        doctor = appt.doctor
        appt_responses.append(
            PatientAppointmentResponse(
                id=str(appt.id),
                doctorId=str(doctor.id) if doctor else "",
                doctorName=doctor.full_name if doctor else "",
                specialty=doctor.doctor_profile.specialty if doctor and doctor.doctor_profile else "",
                date=serialize_utc_iso(appt.appointment_date),
                timeSlot=appt.time_slot,
                consultationType=appt.consultation_type,
                status=appt.status,
                locationOrLink=None,
            )
        )

    result_reports = await db.execute(
        select(MedicalReport)
        .options(selectinload(MedicalReport.verified_by))
        .where(MedicalReport.patient_id == current_user.id)
        .order_by(MedicalReport.created_at.desc())
    )
    reports_by_id = {}
    for report in result_reports.scalars().all():
        resp = _report_to_response(report)
        reports_by_id[resp.id] = resp

    result_generated = await db.execute(
        select(GeneratedReport)
        .where(GeneratedReport.patient_id == current_user.id)
        .order_by(GeneratedReport.created_at.desc())
    )
    for gen_report in result_generated.scalars().all():
        gid = str(gen_report.id)
        if gid not in reports_by_id:
            reports_by_id[gid] = await _generated_report_to_detail_response(
                db, gen_report, prefix="/patient"
            )

    reports = sorted(
        reports_by_id.values(),
        key=lambda r: r.createdAt,
        reverse=True,
    )

    result_scans = await db.execute(
        select(Scan)
        .where(Scan.patient_id == current_user.id)
        .order_by(Scan.created_at.desc())
    )
    scans = [_scan_to_response(scan) for scan in result_scans.scalars().all()]

    return PatientDashboardResponse(
        profile=_user_to_patient_profile_response(current_user),
        scans=scans,
        reports=reports,
        appointments=appt_responses,
    )


@router.get(
    "/doctor/profile",
    response_model=DoctorProfileResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def get_doctor_profile(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve the authenticated doctor's profile."""
    result = await db.execute(
        select(DoctorProfile).where(DoctorProfile.user_id == current_user.id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found.",
        )
    return _doctor_profile_to_response(current_user, profile)


@router.put(
    "/doctor/profile",
    response_model=dict,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def update_doctor_profile(
    request: DoctorProfileRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Update the authenticated doctor's profile information."""
    result = await db.execute(
        select(DoctorProfile).where(DoctorProfile.user_id == current_user.id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found.",
        )

    current_user.full_name = request.fullName
    current_user.phone = request.phone
    profile.specialty = request.specialty
    profile.qualifications = request.qualifications
    profile.experience_years = request.experienceYears
    profile.clinic_or_hospital = request.clinicOrHospital
    profile.location = request.location
    profile.bio = request.bio

    await db.commit()

    return {"message": "Doctor profile updated successfully."}


@router.get(
    "/doctor/dashboard",
    response_model=DoctorDashboardResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def get_doctor_dashboard(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve doctor dashboard data with profile and real cases/appointments."""
    result = await db.execute(
        select(DoctorProfile).where(DoctorProfile.user_id == current_user.id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found.",
        )

    # Get cases assigned to this doctor or unassigned
    result2 = await db.execute(
        select(Case)
        .options(selectinload(Case.patient))
        .where(
            (Case.doctor_id == current_user.id) | (Case.doctor_id.is_(None))
        )
    )
    cases = result2.scalars().all()

    # Get appointments for this doctor
    result3 = await db.execute(
        select(Appointment)
        .options(selectinload(Appointment.patient))
        .where(Appointment.doctor_id == current_user.id)
    )
    appointments = result3.scalars().all()

    appt_responses = []
    for appt in appointments:
        patient = appt.patient
        appt_responses.append(
            DoctorAppointmentItemResponse(
                id=str(appt.id),
                patientName=patient.full_name if patient else "",
                patientId=str(appt.patient_id),
                date=serialize_utc_iso(appt.appointment_date),
                timeSlot=appt.time_slot,
                consultationType=appt.consultation_type,
                status=appt.status,
                reasonForVisit=appt.reason_for_visit,
            )
        )

    return DoctorDashboardResponse(
        profile=_doctor_profile_to_response(current_user, profile),
        cases=[_case_to_summary_response(case) for case in cases],
        appointments=appt_responses,
    )


def _doctor_to_summary_response(user: User, profile: DoctorProfile) -> DoctorSummaryResponse:
    try:
        experience_years = int(profile.experience_years)
    except (TypeError, ValueError):
        experience_years = 0
    return DoctorSummaryResponse(
        id=str(user.id),
        fullName=user.full_name,
        specialty=profile.specialty,
        qualifications=profile.qualifications or "",
        experienceYears=experience_years,
        clinicOrHospital=profile.clinic_or_hospital or "",
        location=profile.location or "",
        rating=None,
        nextAvailableLabel=profile.next_available_label,
        bookingUrl=profile.booking_url,
    )


def _doctor_to_detail_response(user: User, profile: DoctorProfile) -> DoctorProfileDetailResponse:
    summary = _doctor_to_summary_response(user, profile)
    languages = (
        [lang.strip() for lang in (profile.languages or "").split(",") if lang.strip()]
        if profile.languages
        else []
    )
    return DoctorProfileDetailResponse(
        **summary.model_dump(),
        bio=profile.bio,
        languages=languages,
        consultationFeeLabel=profile.consultation_fee_label,
        availableSlots=[],
    )


@router.get(
    "/patient/doctors",
    response_model=list[DoctorSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_patient_doctors(
    specialty: Optional[str] = None,
    location: Optional[str] = None,
    q: Optional[str] = None,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List registered doctors for patients, with optional specialty/location/name filtering."""
    result = await db.execute(
        select(User)
        .options(selectinload(User.doctor_profile))
        .where(User.role == "doctor")
        .where(User.is_active == True)  # noqa: E712
    )
    doctors = result.scalars().all()

    matched = []
    for user in doctors:
        profile = user.doctor_profile
        if not profile:
            continue
        if specialty and profile.specialty.lower() != specialty.lower():
            continue
        if location and (profile.location or "").lower() != location.lower():
            continue
        if q:
            haystack = " ".join(
                [
                    user.full_name or "",
                    profile.specialty or "",
                    profile.clinic_or_hospital or "",
                    profile.location or "",
                ]
            ).lower()
            if q.lower() not in haystack:
                continue
        matched.append(_doctor_to_summary_response(user, profile))

    matched.sort(key=lambda d: d.fullName)
    return matched


@router.get(
    "/patient/doctors/{doctor_id}",
    response_model=DoctorProfileDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_patient_doctor_profile(
    doctor_id: str,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a single doctor's public profile (contact details excluded)."""
    try:
        doctor_uuid = UUID(doctor_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found.",
        )

    result = await db.execute(
        select(User)
        .options(selectinload(User.doctor_profile))
        .where(User.id == doctor_uuid, User.role == "doctor", User.is_active == True)  # noqa: E712
    )
    user = result.scalar_one_or_none()
    if not user or not user.doctor_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found.",
        )
    return _doctor_to_detail_response(user, user.doctor_profile)


def _schedule_to_response(schedule: DoctorSchedule) -> DoctorScheduleResponse:
    return DoctorScheduleResponse(
        id=str(schedule.id),
        doctorId=str(schedule.doctor_id),
        dayOfWeek=schedule.day_of_week,
        startTime=schedule.start_time.strftime("%H:%M"),
        endTime=schedule.end_time.strftime("%H:%M"),
        slotDurationMinutes=schedule.slot_duration_minutes,
        breakStartTime=schedule.break_start_time.strftime("%H:%M") if schedule.break_start_time else None,
        breakEndTime=schedule.break_end_time.strftime("%H:%M") if schedule.break_end_time else None,
        allowInPerson=bool(schedule.allow_in_person),
        allowTeleconsultation=bool(schedule.allow_teleconsultation),
        isActive=schedule.is_active,
        createdAt=schedule.created_at.isoformat(),
        updatedAt=schedule.updated_at.isoformat(),
    )


def _exception_to_response(exc: DoctorScheduleException) -> DoctorScheduleExceptionResponse:
    return DoctorScheduleExceptionResponse(
        id=str(exc.id),
        doctorId=str(exc.doctor_id),
        exceptionDate=exc.exception_date.isoformat(),
        exceptionType=exc.exception_type,
        startTime=exc.start_time.strftime("%H:%M") if exc.start_time else None,
        endTime=exc.end_time.strftime("%H:%M") if exc.end_time else None,
        slotDurationMinutes=exc.slot_duration_minutes,
        breakStartTime=exc.break_start_time.strftime("%H:%M") if exc.break_start_time else None,
        breakEndTime=exc.break_end_time.strftime("%H:%M") if exc.break_end_time else None,
        allowInPerson=bool(exc.allow_in_person),
        allowTeleconsultation=bool(exc.allow_teleconsultation),
        reason=exc.reason,
        createdAt=exc.created_at.isoformat(),
        updatedAt=exc.updated_at.isoformat(),
    )


def _generate_slots_for_day(
    start_time: str,
    end_time: str,
    slot_duration_minutes: int,
) -> list[str]:
    """Generate time slots between start and end time."""
    from datetime import datetime, timedelta

    start = datetime.strptime(start_time, "%H:%M")
    end = datetime.strptime(end_time, "%H:%M")
    slots = []
    current = start
    while current + timedelta(minutes=slot_duration_minutes) <= end:
        slots.append(current.strftime("%H:%M"))
        current += timedelta(minutes=slot_duration_minutes)
    return slots


# ---- Doctor Schedule Management ----

@router.get(
    "/doctor/schedule",
    response_model=list[DoctorScheduleResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def get_doctor_schedule(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve the authenticated doctor's schedule."""
    result = await db.execute(
        select(DoctorSchedule)
        .where(DoctorSchedule.doctor_id == current_user.id)
        .order_by(DoctorSchedule.day_of_week, DoctorSchedule.start_time)
    )
    schedules = result.scalars().all()
    return [_schedule_to_response(s) for s in schedules]


@router.post(
    "/doctor/schedule",
    response_model=DoctorScheduleResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    status_code=status.HTTP_201_CREATED,
)
async def create_doctor_schedule(
    request: DoctorScheduleCreateRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Create a new working-hours interval for the authenticated doctor."""
    # Check for overlapping schedules on the same day
    result = await db.execute(
        select(DoctorSchedule).where(
            DoctorSchedule.doctor_id == current_user.id,
            DoctorSchedule.day_of_week == request.dayOfWeek,
            DoctorSchedule.is_active == True,  # noqa: E712
        )
    )
    existing = result.scalars().all()

    new_start = request.startTime
    new_end = request.endTime
    for existing_schedule in existing:
        if not (new_end <= existing_schedule.start_time.strftime("%H:%M") or new_start >= existing_schedule.end_time.strftime("%H:%M")):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Overlapping schedule on day {request.dayOfWeek}: "
                    f"{existing_schedule.start_time.strftime('%H:%M')}-{existing_schedule.end_time.strftime('%H:%M')}"
                ),
            )

    schedule = DoctorSchedule(
        id=uuid.uuid4(),
        doctor_id=current_user.id,
        day_of_week=request.dayOfWeek,
        start_time=time.fromisoformat(request.startTime),
        end_time=time.fromisoformat(request.endTime),
        slot_duration_minutes=request.slotDurationMinutes,
        break_start_time=time.fromisoformat(request.breakStartTime) if request.breakStartTime else None,
        break_end_time=time.fromisoformat(request.breakEndTime) if request.breakEndTime else None,
        allow_in_person=request.allowInPerson,
        allow_teleconsultation=request.allowTeleconsultation,
        is_active=request.isActive,
    )
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)
    return _schedule_to_response(schedule)


@router.post(
    "/doctor/schedule/bulk",
    response_model=DoctorScheduleBulkCreateResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    status_code=status.HTTP_200_OK,
)
async def bulk_create_doctor_schedule(
    request: DoctorScheduleBulkCreateRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Apply a shared working-hours period across multiple weekdays safely in one transaction."""
    if not request.allowInPerson and not request.allowTeleconsultation:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Enable at least one consultation type (In-Person or Teleconsultation).",
        )

    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    existing_res = await db.execute(
        select(DoctorSchedule).where(
            DoctorSchedule.doctor_id == current_user.id,
            DoctorSchedule.day_of_week.in_(request.daysOfWeek),
        )
    )
    existing_by_day: dict[int, list[DoctorSchedule]] = {d: [] for d in request.daysOfWeek}
    for row in existing_res.scalars().all():
        existing_by_day.setdefault(row.day_of_week, []).append(row)

    new_start = request.startTime
    new_end = request.endTime
    results: list[DoctorScheduleBulkDayResult] = []
    created_count = 0
    replaced_count = 0
    conflict_count = 0

    # Strict check mode: report any day that already has a schedule without mutating DB
    if request.conflictMode == "error":
        conflicts = [d for d in request.daysOfWeek if existing_by_day.get(d)]
        if conflicts:
            for d in request.daysOfWeek:
                existing_rows = existing_by_day.get(d, [])
                if existing_rows:
                    conflict_count += 1
                    summary = ", ".join(
                        f"{r.start_time.strftime('%H:%M')}–{r.end_time.strftime('%H:%M')}"
                        for r in existing_rows
                    )
                    results.append(
                        DoctorScheduleBulkDayResult(
                            dayOfWeek=d,
                            status="conflict",
                            message=f"{day_names[d]} already has schedule period(s): {summary}.",
                        )
                    )
                else:
                    results.append(
                        DoctorScheduleBulkDayResult(
                            dayOfWeek=d,
                            status="created",
                            message=f"{day_names[d]} is ready to be created.",
                        )
                    )
            return DoctorScheduleBulkCreateResponse(
                hasConflicts=True,
                results=results,
                createdCount=0,
                replacedCount=0,
                conflictCount=conflict_count,
            )

    for d in request.daysOfWeek:
        existing_rows = existing_by_day.get(d, [])

        if request.conflictMode == "add" and existing_rows:
            overlaps = [
                r
                for r in existing_rows
                if r.is_active
                and not (
                    new_end <= r.start_time.strftime("%H:%M")
                    or new_start >= r.end_time.strftime("%H:%M")
                )
            ]
            if overlaps:
                conflict_count += 1
                summary = ", ".join(
                    f"{r.start_time.strftime('%H:%M')}–{r.end_time.strftime('%H:%M')}"
                    for r in overlaps
                )
                results.append(
                    DoctorScheduleBulkDayResult(
                        dayOfWeek=d,
                        status="conflict",
                        message=f"{day_names[d]} overlaps existing period(s): {summary}.",
                    )
                )
                continue

        if request.conflictMode == "replace" and existing_rows:
            for old in existing_rows:
                await db.delete(old)
            schedule = DoctorSchedule(
                id=uuid.uuid4(),
                doctor_id=current_user.id,
                day_of_week=d,
                start_time=time.fromisoformat(new_start),
                end_time=time.fromisoformat(new_end),
                slot_duration_minutes=request.slotDurationMinutes,
                break_start_time=time.fromisoformat(request.breakStartTime) if request.breakStartTime else None,
                break_end_time=time.fromisoformat(request.breakEndTime) if request.breakEndTime else None,
                allow_in_person=request.allowInPerson,
                allow_teleconsultation=request.allowTeleconsultation,
                is_active=request.isActive,
            )
            db.add(schedule)
            replaced_count += 1
            results.append(
                DoctorScheduleBulkDayResult(
                    dayOfWeek=d,
                    status="replaced",
                    message=f"{day_names[d]} schedule replaced ({new_start}–{new_end}).",
                    scheduleId=str(schedule.id),
                )
            )
            continue

        schedule = DoctorSchedule(
            id=uuid.uuid4(),
            doctor_id=current_user.id,
            day_of_week=d,
            start_time=time.fromisoformat(new_start),
            end_time=time.fromisoformat(new_end),
            slot_duration_minutes=request.slotDurationMinutes,
            break_start_time=time.fromisoformat(request.breakStartTime) if request.breakStartTime else None,
            break_end_time=time.fromisoformat(request.breakEndTime) if request.breakEndTime else None,
            allow_in_person=request.allowInPerson,
            allow_teleconsultation=request.allowTeleconsultation,
            is_active=request.isActive,
        )
        db.add(schedule)
        created_count += 1
        results.append(
            DoctorScheduleBulkDayResult(
                dayOfWeek=d,
                status="created",
                message=f"{day_names[d]} schedule created ({new_start}–{new_end}).",
                scheduleId=str(schedule.id),
            )
        )

    await db.commit()
    return DoctorScheduleBulkCreateResponse(
        hasConflicts=conflict_count > 0,
        results=results,
        createdCount=created_count,
        replacedCount=replaced_count,
        conflictCount=conflict_count,
    )


@router.patch(
    "/doctor/schedule/{schedule_id}",
    response_model=DoctorScheduleResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def update_doctor_schedule(
    schedule_id: str,
    request: DoctorScheduleUpdateRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Update an existing working-hours interval for the authenticated doctor."""
    try:
        schedule_uuid = UUID(schedule_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Schedule not found.",
        )

    result = await db.execute(
        select(DoctorSchedule).where(
            DoctorSchedule.id == schedule_uuid,
            DoctorSchedule.doctor_id == current_user.id,
        )
    )
    schedule = result.scalar_one_or_none()
    if not schedule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Schedule not found.",
        )

    # Check for conflicts if time or day is being changed
    new_day = request.dayOfWeek if request.dayOfWeek is not None else schedule.day_of_week
    new_start = request.startTime if request.startTime is not None else schedule.start_time.strftime("%H:%M")
    new_end = request.endTime if request.endTime is not None else schedule.end_time.strftime("%H:%M")

    if request.dayOfWeek is not None or request.startTime is not None or request.endTime is not None:
        result = await db.execute(
            select(DoctorSchedule).where(
                DoctorSchedule.doctor_id == current_user.id,
                DoctorSchedule.day_of_week == new_day,
                DoctorSchedule.is_active == True,  # noqa: E712
                DoctorSchedule.id != schedule_uuid,
            )
        )
        existing = result.scalars().all()
        for existing_schedule in existing:
            if not (new_end <= existing_schedule.start_time.strftime("%H:%M") or new_start >= existing_schedule.end_time.strftime("%H:%M")):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Overlapping schedule on day {new_day}: "
                        f"{existing_schedule.start_time.strftime('%H:%M')}-{existing_schedule.end_time.strftime('%H:%M')}"
                    ),
                )

    if request.dayOfWeek is not None:
        schedule.day_of_week = request.dayOfWeek
    if request.startTime is not None:
        schedule.start_time = time.fromisoformat(request.startTime)
    if request.endTime is not None:
        schedule.end_time = time.fromisoformat(request.endTime)
    if schedule.end_time <= schedule.start_time:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="endTime must be after startTime.",
        )
    if request.slotDurationMinutes is not None:
        schedule.slot_duration_minutes = request.slotDurationMinutes
    if "breakStartTime" in request.model_fields_set:
        schedule.break_start_time = time.fromisoformat(request.breakStartTime) if request.breakStartTime else None
    if "breakEndTime" in request.model_fields_set:
        schedule.break_end_time = time.fromisoformat(request.breakEndTime) if request.breakEndTime else None
    if (schedule.break_start_time is None) != (schedule.break_end_time is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Both breakStartTime and breakEndTime must be provided together.",
        )
    if schedule.break_start_time and schedule.break_end_time:
        if schedule.break_end_time <= schedule.break_start_time:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="breakEndTime must be after breakStartTime.",
            )
        if schedule.break_start_time < schedule.start_time or schedule.break_end_time > schedule.end_time:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Break period must fall within working hours.",
            )
    if request.allowInPerson is not None:
        schedule.allow_in_person = request.allowInPerson
    if request.allowTeleconsultation is not None:
        schedule.allow_teleconsultation = request.allowTeleconsultation
    if not schedule.allow_in_person and not schedule.allow_teleconsultation:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one consultation type must be enabled.",
        )
    if request.isActive is not None:
        schedule.is_active = request.isActive

    await db.commit()
    await db.refresh(schedule)
    return _schedule_to_response(schedule)


@router.delete(
    "/doctor/schedule/{schedule_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def delete_doctor_schedule(
    schedule_id: str,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Delete a working-hours interval for the authenticated doctor."""
    try:
        schedule_uuid = UUID(schedule_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Schedule not found.",
        )

    result = await db.execute(
        select(DoctorSchedule).where(
            DoctorSchedule.id == schedule_uuid,
            DoctorSchedule.doctor_id == current_user.id,
        )
    )
    schedule = result.scalar_one_or_none()
    if not schedule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Schedule not found.",
        )

    await db.delete(schedule)
    await db.commit()
    return {"message": "Schedule deleted successfully."}


# ---- Doctor Schedule Exceptions (date-specific) ----

@router.get(
    "/doctor/schedule/exceptions",
    response_model=list[DoctorScheduleExceptionResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_doctor_schedule_exceptions(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List date-specific exceptions for the authenticated doctor."""
    result = await db.execute(
        select(DoctorScheduleException)
        .where(DoctorScheduleException.doctor_id == current_user.id)
        .order_by(DoctorScheduleException.exception_date.desc())
    )
    return [_exception_to_response(e) for e in result.scalars().all()]


@router.post(
    "/doctor/schedule/exceptions",
    response_model=DoctorScheduleExceptionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def create_doctor_schedule_exception(
    request: DoctorScheduleExceptionCreateRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Create a date-specific leave, unavailable day, or special availability override."""
    try:
        exc_date = date_type.fromisoformat(request.exceptionDate)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid exceptionDate format.",
        )

    start_t = time.fromisoformat(request.startTime) if request.startTime else None
    end_t = time.fromisoformat(request.endTime) if request.endTime else None
    b_start = time.fromisoformat(request.breakStartTime) if request.breakStartTime else None
    b_end = time.fromisoformat(request.breakEndTime) if request.breakEndTime else None

    if request.exceptionType == "special_availability":
        if not start_t or not end_t or end_t <= start_t:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="special_availability requires valid startTime and endTime with endTime after startTime.",
            )
        if not request.allowInPerson and not request.allowTeleconsultation:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="At least one consultation type must be enabled.",
            )
        if (b_start is None) != (b_end is None) or (b_start and b_end and (b_end <= b_start or b_start < start_t or b_end > end_t)):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Break period must have valid start/end times inside the working window.",
            )

    exc = DoctorScheduleException(
        id=uuid.uuid4(),
        doctor_id=current_user.id,
        exception_date=exc_date,
        exception_type=request.exceptionType,
        start_time=start_t,
        end_time=end_t,
        slot_duration_minutes=request.slotDurationMinutes if request.exceptionType == "special_availability" else None,
        break_start_time=b_start,
        break_end_time=b_end,
        allow_in_person=request.allowInPerson,
        allow_teleconsultation=request.allowTeleconsultation,
        reason=request.reason,
    )
    db.add(exc)
    await db.commit()
    await db.refresh(exc)
    return _exception_to_response(exc)


@router.delete(
    "/doctor/schedule/exceptions/{exception_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def delete_doctor_schedule_exception(
    exception_id: str,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Delete a date-specific schedule exception owned by the authenticated doctor."""
    try:
        exc_uuid = UUID(exception_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exception not found.")

    result = await db.execute(
        select(DoctorScheduleException).where(
            DoctorScheduleException.id == exc_uuid,
            DoctorScheduleException.doctor_id == current_user.id,
        )
    )
    exc = result.scalar_one_or_none()
    if not exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exception not found.")

    await db.delete(exc)
    await db.commit()
    return {"message": "Schedule exception deleted successfully."}


# ---- Patient Availability ----

@router.get(
    "/patient/doctors/{doctor_id}/availability",
    response_model=DoctorAvailabilityResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_doctor_availability(
    doctor_id: str,
    date: str,
    consultationType: Optional[str] = None,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Get available time slots for a doctor on a specific date in Asia/Kolkata."""
    from app.services.scheduling import compute_doctor_available_slots

    try:
        doctor_uuid = UUID(doctor_id)
        query_date = datetime.fromisoformat(date).date()
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid doctor ID or date format.",
        )

    if consultationType and consultationType not in ("in_person", "teleconsultation"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid consultationType.",
        )

    result = await db.execute(
        select(User)
        .options(selectinload(User.doctor_profile))
        .where(User.id == doctor_uuid, User.role == "doctor", User.is_active == True)  # noqa: E712
    )
    doctor = result.scalar_one_or_none()
    if not doctor or not doctor.doctor_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found.",
        )

    slots, has_schedule, message = await compute_doctor_available_slots(
        db,
        doctor_uuid,
        query_date,
        consultation_type=consultationType,
    )
    return DoctorAvailabilityResponse(
        slots=slots,
        hasSchedule=has_schedule,
        timezone="Asia/Kolkata",
        message=message,
    )