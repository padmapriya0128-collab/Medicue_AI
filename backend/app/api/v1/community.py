from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def _to_ist(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST)
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select, and_, update, inspect as sa_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.api.deps import require_role
from app.models.user import (
    User,
    CommunityProgram,
    CommunityRegistration,
    EventCollectionRun,
    EventSource,
)
from app.schemas.auth import (
    CommunityProgramResponse,
    CommunityProgramCreateRequest,
    CommunityProgramUpdateRequest,
    CommunityRegistrationRequest,
    CommunityRegistrationResponse,
    EventCollectionRunResponse,
    EventSourceResponse,
    ErrorResponse,
)
from app.services.event_discovery.classifier import (
    location_priority_rank,
    trust_label_for_level,
)
from app.services.event_discovery.collector import (
    collect_all_enabled_sources,
    seed_default_sources,
)
from app.services.event_discovery.security import safe_external_url

router = APIRouter()

ACTIVE_PROGRAM_STATUSES = ("active", "upcoming", "ongoing")
ALLOWED_PROGRAM_TYPES = ("medical_camp", "health_workshop", "healthcare_event")

TYPE_TO_PATH = {
    "medical_camp": "/patient/community/camps",
    "health_workshop": "/patient/community/workshops",
    "healthcare_event": "/patient/community/events",
}


def _format_date_label(dt: datetime) -> str:
    return _to_ist(dt).strftime("%b %d, %Y")


def _format_schedule_label(starts_at: datetime, ends_at: datetime) -> str:
    starts_ist = _to_ist(starts_at)
    ends_ist = _to_ist(ends_at)
    if (
        starts_ist.time().replace(microsecond=0) == time(0, 0)
        and ends_ist.time().replace(microsecond=0) == time(0, 0)
    ):
        return "All day (IST)"
    return f"{starts_ist.strftime('%I:%M %p')} – {ends_ist.strftime('%I:%M %p')} IST"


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
    source_urls: list[str] = []
    if "source_links" not in sa_inspect(program).unloaded and program.source_links:
        for link in program.source_links:
            safe = safe_external_url(link.source_url)
            if safe and safe not in source_urls:
                source_urls.append(safe)
    primary_source = safe_external_url(program.source_url)
    if primary_source and primary_source not in source_urls:
        source_urls.insert(0, primary_source)

    cost_status = program.cost_status or "unspecified"
    cost_label = (
        "FREE"
        if cost_status == "free"
        else (program.cost_label or "Fee not specified")
    )
    return CommunityProgramResponse(
        id=str(program.id),
        type=program.program_type,
        title=program.title,
        organizer=program.organizer,
        description=program.description,
        location=program.location,
        city=program.city,
        state=program.state,
        country=program.country or "India",
        venue=program.venue,
        timezoneName=program.timezone_name or "Asia/Kolkata",
        deliveryMode=program.delivery_mode or "offline",
        costStatus=cost_status,
        costLabel=cost_label,
        dateLabel=_format_date_label(starts_at),
        scheduleLabel=_format_schedule_label(starts_at, ends_at),
        registrationUrl=safe_external_url(program.registration_url),
        officialEventUrl=safe_external_url(program.official_event_url),
        sourceUrl=primary_source,
        sourceName=program.source_name,
        sourceUrls=source_urls,
        posterUrl=safe_external_url(program.poster_url),
        trustLevel=program.trust_level or "public_organization",
        trustLabel=trust_label_for_level(program.trust_level),
        lastVerifiedAt=program.last_verified_at.isoformat() if program.last_verified_at else None,
        isDiscovered=bool(program.is_discovered),
        seatsInfo=_format_seats_info(program.seats_total, program.seats_available),
        topics=[str(t) for t in topics],
        status=program.status,
        startsAt=starts_at.isoformat(),
        endsAt=ends_at.isoformat(),
    )


def _aware_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


async def _list_active_programs(
    db: AsyncSession,
    program_type: str,
    *,
    response: Response | None = None,
    q: Optional[str] = None,
    state: Optional[str] = None,
    city: Optional[str] = None,
    mode: Optional[str] = None,
    cost: Optional[str] = None,
    organizer: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    include_expired: bool = False,
    page: int = 1,
    page_size: int = 50,
) -> list[CommunityProgramResponse]:
    now = datetime.now(timezone.utc)
    conditions = [CommunityProgram.program_type == program_type]
    if not include_expired:
        conditions.append(CommunityProgram.status.in_(ACTIVE_PROGRAM_STATUSES))
        conditions.append(CommunityProgram.ends_at > now)
    else:
        conditions.append(CommunityProgram.status != "inactive")

    result = await db.execute(
        select(CommunityProgram)
        .options(selectinload(CommunityProgram.source_links))
        .where(and_(*conditions))
    )
    programs = list(result.scalars().all())

    parsed_from = None
    parsed_to = None
    if date_from:
        try:
            parsed_from = datetime.fromisoformat(date_from).date()
        except ValueError:
            parsed_from = None
    if date_to:
        try:
            parsed_to = datetime.fromisoformat(date_to).date()
        except ValueError:
            parsed_to = None

    filtered: list[CommunityProgram] = []
    q_norm = (q or "").strip().lower()
    state_norm = (state or "").strip().lower()
    city_norm = (city or "").strip().lower()
    mode_norm = (mode or "").strip().lower()
    cost_norm = (cost or "").strip().lower()
    org_norm = (organizer or "").strip().lower()

    for p in programs:
        if q_norm:
            haystack = " ".join(
                [p.title or "", p.organizer or "", p.description or "", p.location or "", p.city or "", p.state or ""]
            ).lower()
            if q_norm not in haystack:
                continue
        if state_norm and (p.state or "").lower() != state_norm:
            continue
        if city_norm and city_norm not in (p.city or p.location or "").lower():
            continue
        if mode_norm and (p.delivery_mode or "offline").lower() != mode_norm:
            continue
        if cost_norm and (p.cost_status or "unspecified").lower() != cost_norm:
            continue
        if org_norm and org_norm not in (p.organizer or "").lower():
            continue
        p_date = _aware_utc(p.starts_at).date()
        if parsed_from and p_date < parsed_from:
            continue
        if parsed_to and p_date > parsed_to:
            continue
        filtered.append(p)

    # Location priority: 0=Coimbatore, 1=Tamil Nadu, 2=Other India, 3=Online anywhere
    filtered.sort(
        key=lambda p: (
            location_priority_rank(
                city=p.city,
                state=p.state,
                delivery_mode=p.delivery_mode,
            ),
            _aware_utc(p.starts_at),
        )
    )

    total = len(filtered)
    safe_page = max(1, page)
    safe_size = max(1, min(page_size, 100))
    start_idx = (safe_page - 1) * safe_size
    page_items = filtered[start_idx : start_idx + safe_size]

    if response is not None:
        response.headers["X-Total-Count"] = str(total)
        response.headers["X-Page"] = str(safe_page)
        response.headers["X-Page-Size"] = str(safe_size)
        latest_verified = max(
            (_aware_utc(p.last_verified_at) for p in programs if p.last_verified_at),
            default=None,
        )
        if latest_verified:
            response.headers["X-Last-Updated"] = latest_verified.isoformat()

    return [_community_program_to_response(program) for program in page_items]


# ---- Patient: list community programs ----

@router.get(
    "/patient/community/camps",
    response_model=list[CommunityProgramResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_medical_camps(
    response: Response,
    q: Optional[str] = None,
    state: Optional[str] = None,
    city: Optional[str] = None,
    mode: Optional[str] = None,
    cost: Optional[str] = None,
    organizer: Optional[str] = None,
    dateFrom: Optional[str] = None,
    dateTo: Optional[str] = None,
    includeExpired: bool = False,
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List medical camps with India-wide priority sorting and filters."""
    return await _list_active_programs(
        db,
        "medical_camp",
        response=response,
        q=q,
        state=state,
        city=city,
        mode=mode,
        cost=cost,
        organizer=organizer,
        date_from=dateFrom,
        date_to=dateTo,
        include_expired=includeExpired,
        page=page,
        page_size=pageSize,
    )


@router.get(
    "/patient/community/workshops",
    response_model=list[CommunityProgramResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_health_workshops(
    response: Response,
    q: Optional[str] = None,
    state: Optional[str] = None,
    city: Optional[str] = None,
    mode: Optional[str] = None,
    cost: Optional[str] = None,
    organizer: Optional[str] = None,
    dateFrom: Optional[str] = None,
    dateTo: Optional[str] = None,
    includeExpired: bool = False,
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List health workshops with India-wide priority sorting and filters."""
    return await _list_active_programs(
        db,
        "health_workshop",
        response=response,
        q=q,
        state=state,
        city=city,
        mode=mode,
        cost=cost,
        organizer=organizer,
        date_from=dateFrom,
        date_to=dateTo,
        include_expired=includeExpired,
        page=page,
        page_size=pageSize,
    )


@router.get(
    "/patient/community/events",
    response_model=list[CommunityProgramResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_healthcare_events(
    response: Response,
    q: Optional[str] = None,
    state: Optional[str] = None,
    city: Optional[str] = None,
    mode: Optional[str] = None,
    cost: Optional[str] = None,
    organizer: Optional[str] = None,
    dateFrom: Optional[str] = None,
    dateTo: Optional[str] = None,
    includeExpired: bool = False,
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List healthcare events with India-wide priority sorting and filters."""
    return await _list_active_programs(
        db,
        "healthcare_event",
        response=response,
        q=q,
        state=state,
        city=city,
        mode=mode,
        cost=cost,
        organizer=organizer,
        date_from=dateFrom,
        date_to=dateTo,
        include_expired=includeExpired,
        page=page,
        page_size=pageSize,
    )


# ---- Admin: event source registry & manual sync ----


def _source_to_response(source: EventSource) -> EventSourceResponse:
    return EventSourceResponse(
        id=str(source.id),
        name=source.name,
        baseUrl=source.base_url,
        sourceCategory=source.source_category,
        geographicCoverage=source.geographic_coverage,
        sourceType=source.source_type,
        collectionMethod=source.collection_method,
        allowedDomains=list(source.allowed_domains or []),
        enabled=source.enabled,
        trustLevel=source.trust_level,
        robotsStatus=source.robots_status,
        usageRestrictions=source.usage_restrictions,
        lastCheckedAt=source.last_checked_at.isoformat() if source.last_checked_at else None,
        lastSuccessfulAt=source.last_successful_at.isoformat() if source.last_successful_at else None,
        lastError=source.last_error,
    )


def _run_to_response(run: EventCollectionRun) -> EventCollectionRunResponse:
    return EventCollectionRunResponse(
        id=str(run.id),
        sourceId=str(run.source_id),
        startedAt=run.started_at.isoformat(),
        finishedAt=run.finished_at.isoformat() if run.finished_at else None,
        status=run.status,
        eventsFound=run.events_found,
        eventsCreated=run.events_created,
        eventsUpdated=run.events_updated,
        eventsSkipped=run.events_skipped,
        errorMessage=run.error_message,
    )


@router.get(
    "/admin/event-sources",
    response_model=list[EventSourceResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_event_sources(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List the configured public event source registry (privileged role only)."""
    await seed_default_sources(db)
    result = await db.execute(select(EventSource).order_by(EventSource.name))
    return [_source_to_response(s) for s in result.scalars().all()]


@router.get(
    "/admin/event-collection-runs",
    response_model=list[EventCollectionRunResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_event_collection_runs(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List recent event discovery collection runs (privileged role only)."""
    result = await db.execute(
        select(EventCollectionRun)
        .order_by(EventCollectionRun.started_at.desc())
        .limit(limit)
    )
    return [_run_to_response(r) for r in result.scalars().all()]


@router.post(
    "/admin/event-sources/sync",
    response_model=list[EventCollectionRunResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def sync_event_sources_now(
    force: bool = Query(False),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Manually trigger collection across enabled public sources (privileged role only)."""
    runs = await collect_all_enabled_sources(db, bypass_cache=force)
    return [_run_to_response(r) for r in runs]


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
        select(CommunityProgram)
        .options(selectinload(CommunityProgram.source_links))
        .where(CommunityProgram.id == program_uuid)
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
        select(CommunityProgram)
        .options(selectinload(CommunityProgram.source_links))
        .where(CommunityProgram.id == program_uuid)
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
        select(CommunityProgram)
        .options(selectinload(CommunityProgram.source_links))
        .where(CommunityProgram.id == program_uuid)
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
        select(CommunityProgram)
        .options(selectinload(CommunityProgram.source_links))
        .where(CommunityProgram.id == program_uuid)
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
