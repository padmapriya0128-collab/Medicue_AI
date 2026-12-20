from typing import Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.api.deps import get_current_user, require_role
from app.api.v1.medical_records import _report_to_response
from app.api.v1.scans import _scan_to_response
from app.models.user import (
    User,
    PatientProfile,
    DoctorProfile,
    Appointment,
    Case,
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
        date=appt.appointment_date.isoformat(),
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
                date=appt.appointment_date.isoformat(),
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
    reports = [_report_to_response(report) for report in result_reports.scalars().all()]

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
                date=appt.appointment_date.isoformat(),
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