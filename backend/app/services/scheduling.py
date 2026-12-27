"""Shared doctor scheduling and Asia/Kolkata slot calculation service.

Used identically by:
- GET /patient/doctors/{doctor_id}/availability
- POST /patient/appointments
- PATCH /doctor/appointments/{appointment_id} (reschedule)
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Appointment, DoctorSchedule, DoctorScheduleException

IST = ZoneInfo("Asia/Kolkata")
BOOKED_STATUSES = ("pending", "confirmed", "rescheduled")


def now_ist() -> datetime:
    return datetime.now(IST)


def parse_appointment_date_ist(raw_date: str) -> datetime:
    """Parse an ISO date or datetime string into timezone-aware UTC representing the IST date."""
    text = (raw_date or "").strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        d = date.fromisoformat(text)
        local_dt = datetime(d.year, d.month, d.day, 0, 0, tzinfo=IST)
        return local_dt.astimezone(timezone.utc)
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=IST)
    return parsed.astimezone(timezone.utc)


def appointment_date_to_ist_date(dt: datetime) -> date:
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    return aware.astimezone(IST).date()


def serialize_utc_iso(dt: datetime) -> str:
    """Serialize a stored UTC datetime with explicit UTC 'Z' suffix; preserve existing offsets."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    return dt.isoformat()


def generate_slots_for_window(
    start_time: time,
    end_time: time,
    slot_duration_minutes: int,
    *,
    break_start: Optional[time] = None,
    break_end: Optional[time] = None,
) -> list[str]:
    """Generate HH:MM slots in [start_time, end_time), excluding any overlapping break."""
    if slot_duration_minutes <= 0 or end_time <= start_time:
        return []
    anchor = date(2000, 1, 1)
    current = datetime.combine(anchor, start_time)
    end_dt = datetime.combine(anchor, end_time)
    step = timedelta(minutes=slot_duration_minutes)

    b_start = datetime.combine(anchor, break_start) if break_start else None
    b_end = datetime.combine(anchor, break_end) if break_end else None
    has_break = b_start is not None and b_end is not None and b_end > b_start

    slots: list[str] = []
    while current + step <= end_dt:
        slot_end = current + step
        if has_break and not (slot_end <= b_start or current >= b_end):
            current += step
            continue
        slots.append(current.strftime("%H:%M"))
        current += step
    return slots


def _mode_allowed(
    consultation_type: Optional[str],
    allow_in_person: bool,
    allow_teleconsultation: bool,
) -> bool:
    if not consultation_type:
        return allow_in_person or allow_teleconsultation
    if consultation_type == "in_person":
        return allow_in_person
    if consultation_type == "teleconsultation":
        return allow_teleconsultation
    return False


async def compute_doctor_available_slots(
    db: AsyncSession,
    doctor_id: UUID,
    query_date: date,
    *,
    consultation_type: Optional[str] = None,
    exclude_appointment_id: Optional[UUID] = None,
    current_time_ist: Optional[datetime] = None,
) -> tuple[list[str], bool, Optional[str]]:
    """Return (available_slots, has_schedule, message) for doctor/date/consultation_type."""
    now_local = current_time_ist.astimezone(IST) if current_time_ist else now_ist()
    if query_date < now_local.date():
        return [], True, "Please select today or a future date."

    # 1. Check date-specific exceptions first
    exc_res = await db.execute(
        select(DoctorScheduleException).where(
            DoctorScheduleException.doctor_id == doctor_id,
            DoctorScheduleException.exception_date == query_date,
        )
    )
    exceptions = list(exc_res.scalars().all())
    if any(e.exception_type in ("unavailable", "leave") for e in exceptions):
        reason = next((e.reason for e in exceptions if e.reason), None)
        msg = (
            f"Doctor is unavailable on this date ({reason})."
            if reason
            else "Doctor is unavailable on this date."
        )
        return [], True, msg

    special_windows = [
        e for e in exceptions if e.exception_type == "special_availability" and e.start_time and e.end_time
    ]

    all_slots: list[str] = []
    if special_windows:
        has_schedule = True
        for win in special_windows:
            if not _mode_allowed(consultation_type, win.allow_in_person, win.allow_teleconsultation):
                continue
            all_slots.extend(
                generate_slots_for_window(
                    win.start_time,
                    win.end_time,
                    win.slot_duration_minutes or 30,
                    break_start=win.break_start_time,
                    break_end=win.break_end_time,
                )
            )
    else:
        # 2. Check whether doctor has any active weekly schedule at all
        any_sched_res = await db.execute(
            select(DoctorSchedule.id)
            .where(
                DoctorSchedule.doctor_id == doctor_id,
                DoctorSchedule.is_active == True,  # noqa: E712
            )
            .limit(1)
        )
        if any_sched_res.first() is None:
            return (
                [],
                False,
                "This doctor has not configured an availability schedule yet.",
            )
        has_schedule = True

        day_res = await db.execute(
            select(DoctorSchedule).where(
                DoctorSchedule.doctor_id == doctor_id,
                DoctorSchedule.day_of_week == query_date.weekday(),
                DoctorSchedule.is_active == True,  # noqa: E712
            )
        )
        schedules = list(day_res.scalars().all())
        if not schedules:
            return [], True, "No available slots for this date. Please select another date."

        for sched in schedules:
            if not _mode_allowed(consultation_type, sched.allow_in_person, sched.allow_teleconsultation):
                continue
            all_slots.extend(
                generate_slots_for_window(
                    sched.start_time,
                    sched.end_time,
                    sched.slot_duration_minutes,
                    break_start=sched.break_start_time,
                    break_end=sched.break_end_time,
                )
            )

    if not all_slots:
        if consultation_type:
            mode_label = "in-person" if consultation_type == "in_person" else "teleconsultation"
            return [], has_schedule, f"No {mode_label} slots are available on this date."
        return [], has_schedule, "No available slots for this date. Please select another date."

    # Deduplicate and sort
    unique_slots = sorted(set(all_slots))

    # 3. Exclude past times if query_date is today in Asia/Kolkata
    if query_date == now_local.date():
        cutoff = now_local.strftime("%H:%M")
        unique_slots = [s for s in unique_slots if s > cutoff]

    # 4. Exclude already-booked appointments on this IST calendar date
    start_utc = datetime(query_date.year, query_date.month, query_date.day, 0, 0, tzinfo=IST).astimezone(timezone.utc)
    end_utc = datetime(query_date.year, query_date.month, query_date.day, 23, 59, 59, tzinfo=IST).astimezone(timezone.utc)

    # Also allow legacy UTC-midnight stored dates on the same date window
    legacy_start = datetime.combine(query_date, time.min, tzinfo=timezone.utc)
    legacy_end = datetime.combine(query_date, time.max, tzinfo=timezone.utc)
    query_start = min(start_utc, legacy_start)
    query_end = max(end_utc, legacy_end)

    appt_query = select(Appointment).where(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_date >= query_start,
        Appointment.appointment_date <= query_end,
        Appointment.status.in_(BOOKED_STATUSES),
    )
    if exclude_appointment_id is not None:
        appt_query = appt_query.where(Appointment.id != exclude_appointment_id)

    appt_res = await db.execute(appt_query)
    booked_slots = {
        a.time_slot
        for a in appt_res.scalars().all()
        if appointment_date_to_ist_date(a.appointment_date) == query_date
        or a.appointment_date.date() == query_date
    }

    available = [s for s in unique_slots if s not in booked_slots]
    return (
        available,
        has_schedule,
        None if available else "No available slots for this date. Please select another date.",
    )
