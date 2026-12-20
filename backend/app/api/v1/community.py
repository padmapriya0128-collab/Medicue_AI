from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, and_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.api.deps import require_role
from app.models.user import User, CommunityProgram, CommunityRegistration
from app.schemas.auth import (
    CommunityProgramResponse,
    CommunityProgramCreateRequest,
    CommunityProgramUpdateRequest,
    CommunityRegistrationRequest,
    CommunityRegistrationResponse,
    ErrorResponse,
)

router = APIRouter()

ACTIVE_PROGRAM_STATUSES = ("active",)
ALLOWED_PROGRAM_TYPES = ("medical_camp", "health_workshop", "healthcare_event")

TYPE_TO_PATH = {
    "medical_camp": "/patient/community/camps",
    "health_workshop": "/patient/community/workshops",
    "healthcare_event": "/patient/community/events",
}


def _format_date_label(dt: datetime) -> str:
    return dt.strftime("%b %d, %Y")


def _format_schedule_label(starts_at: datetime, ends_at: datetime) -> str:
    return f"{starts_at.strftime('%I:%M %p')} – {ends_at.strftime('%I:%M %p')}"


def _format_seats_info(seats_total: Optional[int], seats_available: Optional[int]) -> Optional[str]:
    if seats_total is None and seats_available is None:
        return None
    if seats_total is not None and seats_available is not None:
        if seats_total <= 0:
            return "Registration closed"
        return f"{seats_available} of {seats_total} seats available"
    if seats_available is not None:
        return f"{seats_available} seats available"
    return f"{seats_total} total seats"


def _community_program_to_response(program: CommunityProgram) -> CommunityProgramResponse:
    starts_at = program.starts_at
    ends_at = program.ends_at
    if starts_at.tzinfo is None:
        starts_at = starts_at.replace(tzinfo=timezone.utc)
    if ends_at.tzinfo is None:
        ends_at = ends_at.replace(tzinfo=timezone.utc)
    topics = program.topics if isinstance(program.topics, list) else []
    return CommunityProgramResponse(
        id=str(program.id),
        type=program.program_type,
        title=program.title,
        organizer=program.organizer,
        description=program.description,
        location=program.location,
        dateLabel=_format_date_label(starts_at),
        scheduleLabel=_format_schedule_label(starts_at, ends_at),
        registrationUrl=program.registration_url,
        seatsInfo=_format_seats_info(program.seats_total, program.seats_available),
        topics=[str(t) for t in topics],
        status=program.status,
        startsAt=starts_at.isoformat(),
        endsAt=ends_at.isoformat(),
    )


async def _list_active_programs(
    db: AsyncSession, program_type: str
) -> list[CommunityProgramResponse]:
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(CommunityProgram)
        .where(
            and_(
                CommunityProgram.program_type == program_type,
                CommunityProgram.status == "active",
                CommunityProgram.ends_at > now,
            )
        )
        .order_by(CommunityProgram.starts_at.asc())
    )
    return [
        _community_program_to_response(program)
        for program in result.scalars().all()
    ]


# ---- Patient: list community programs ----

@router.get(
    "/patient/community/camps",
    response_model=list[CommunityProgramResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_medical_camps(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List active, non-expired medical camps."""
    return await _list_active_programs(db, "medical_camp")


@router.get(
    "/patient/community/workshops",
    response_model=list[CommunityProgramResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_health_workshops(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List active, non-expired health workshops."""
    return await _list_active_programs(db, "health_workshop")


@router.get(
    "/patient/community/events",
    response_model=list[CommunityProgramResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_healthcare_events(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List active, non-expired healthcare events."""
    return await _list_active_programs(db, "healthcare_event")


@router.get(
    "/patient/community/programs/{program_id}",
    response_model=CommunityProgramResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_community_program(
    program_id: str,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a single community program by ID."""
    try:
        program_uuid = UUID(program_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Program not found.",
        )
    result = await db.execute(
        select(CommunityProgram).where(CommunityProgram.id == program_uuid)
    )
    program = result.scalar_one_or_none()
    if not program:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Program not found.",
        )
    return _community_program_to_response(program)


# ---- Patient: register for a program ----

@router.post(
    "/patient/community/register",
    response_model=CommunityRegistrationResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def register_community_program(
    request: CommunityRegistrationRequest,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Register the authenticated patient for a community program."""
    try:
        program_uuid = UUID(request.programId)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Program not found.",
        )

    result = await db.execute(
        select(CommunityProgram).where(CommunityProgram.id == program_uuid)
    )
    program = result.scalar_one_or_none()
    if not program:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Program not found.",
        )
    if program.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This program is not open for registration.",
        )
    now = datetime.now(timezone.utc)
    ends_at = program.ends_at
    if ends_at.tzinfo is None:
        ends_at = ends_at.replace(tzinfo=timezone.utc)
    if ends_at <= now:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This program has already ended.",
        )

    existing = await db.execute(
        select(CommunityRegistration).where(
            CommunityRegistration.program_id == program.id,
            CommunityRegistration.patient_id == current_user.id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already registered for this program.",
        )

    if program.seats_available is not None and program.seats_available <= 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No seats are available for this program.",
        )

    registration = CommunityRegistration(
        program_id=program.id,
        patient_id=current_user.id,
        attendee_name=request.attendeeName,
        attendee_phone=request.attendeePhone,
        attendee_email=request.attendeeEmail,
        notes=request.notes,
    )
    db.add(registration)

    # Atomically decrement available seats when they are tracked, so concurrent
    # registrations cannot oversubscribe the program.
    if program.seats_available is not None:
        seat_result = await db.execute(
            update(CommunityProgram)
            .where(
                CommunityProgram.id == program.id,
                CommunityProgram.seats_available > 0,
            )
            .values(seats_available=CommunityProgram.seats_available - 1)
        )
        if seat_result.rowcount == 0:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="No seats are available for this program.",
            )

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already registered for this program.",
        )
    return CommunityRegistrationResponse(
        message=f"Registered for {program.title}."
    )


# ---- Doctor/staff: manage community programs ----

@router.post(
    "/doctor/community/programs",
    response_model=CommunityProgramResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def create_community_program(
    request: CommunityProgramCreateRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Create a community program. Restricted to registered doctors."""
    try:
        starts_at = datetime.fromisoformat(request.startsAt)
        ends_at = datetime.fromisoformat(request.endsAt)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="startsAt and endsAt must be valid ISO-8601 datetimes.",
        )
    if ends_at <= starts_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="endsAt must be after startsAt.",
        )

    program = CommunityProgram(
        title=request.title,
        program_type=request.programType,
        organizer=request.organizer,
        description=request.description,
        location=request.location,
        starts_at=starts_at,
        ends_at=ends_at,
        registration_url=request.registrationUrl,
        seats_total=request.seatsTotal,
        seats_available=request.seatsTotal,
        status="active",
        topics=request.topics,
        created_by_id=current_user.id,
    )
    db.add(program)
    await db.commit()
    await db.refresh(program)
    return _community_program_to_response(program)


@router.patch(
    "/doctor/community/programs/{program_id}",
    response_model=CommunityProgramResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def update_community_program(
    program_id: str,
    request: CommunityProgramUpdateRequest,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Update a community program. Only the creating doctor may update it."""
    try:
        program_uuid = UUID(program_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Program not found.",
        )
    result = await db.execute(
        select(CommunityProgram).where(CommunityProgram.id == program_uuid)
    )
    program = result.scalar_one_or_none()
    if not program:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Program not found.",
        )
    if program.created_by_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the doctor who created this program can update it.",
        )

    update_data = request.model_dump(exclude_unset=True)
    if "startsAt" in update_data or "endsAt" in update_data:
        new_starts = update_data.get("startsAt", program.starts_at.isoformat())
        new_ends = update_data.get("endsAt", program.ends_at.isoformat())
        try:
            parsed_starts = datetime.fromisoformat(new_starts)
            parsed_ends = datetime.fromisoformat(new_ends)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="startsAt and endsAt must be valid ISO-8601 datetimes.",
            )
        if parsed_ends <= parsed_starts:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="endsAt must be after startsAt.",
            )
        program.starts_at = parsed_starts
        program.ends_at = parsed_ends

    field_map = {
        "title": "title",
        "organizer": "organizer",
        "description": "description",
        "location": "location",
        "registrationUrl": "registration_url",
        "seatsTotal": "seats_total",
        "seatsAvailable": "seats_available",
        "status": "status",
        "topics": "topics",
    }
    for api_field, column in field_map.items():
        if api_field in update_data:
            setattr(program, column, update_data[api_field])

    await db.commit()
    await db.refresh(program)
    return _community_program_to_response(program)


@router.delete(
    "/doctor/community/programs/{program_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def cancel_community_program(
    program_id: str,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a community program (marks it cancelled). Restricted to registered doctors."""
    try:
        program_uuid = UUID(program_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Program not found.",
        )
    result = await db.execute(
        select(CommunityProgram).where(CommunityProgram.id == program_uuid)
    )
    program = result.scalar_one_or_none()
    if not program:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Program not found.",
        )
    if program.created_by_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the doctor who created this program can cancel it.",
        )
    program.status = "cancelled"
    await db.commit()
    return {"message": "Program cancelled."}
