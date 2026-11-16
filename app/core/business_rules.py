"""Core business rule functions — pure logic, no HTTP, no DB queries."""
from datetime import date, datetime, time
from typing import Optional


SLOT_DURATION_MINUTES = 30
VALID_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
VALID_SPECIALIZATIONS = [
    "Cardiology", "Paediatrics", "General Medicine", "Dermatology", "Orthopedics"
]


def time_from_str(t: str) -> time:
    """Parse HH:MM string to time object."""
    h, m = map(int, t.split(":"))
    return time(h, m)


def time_to_minutes(t: time) -> int:
    """Convert time to total minutes since midnight."""
    return t.hour * 60 + t.minute


def minutes_to_time_str(minutes: int) -> str:
    """Convert minutes since midnight to HH:MM string."""
    h, m = divmod(minutes, 60)
    return f"{h:02d}:{m:02d}"


def calculate_end_time(start_time_str: str) -> str:
    """Calculate end time given a start time string (adds SLOT_DURATION_MINUTES)."""
    start = time_from_str(start_time_str)
    start_mins = time_to_minutes(start)
    end_mins = start_mins + SLOT_DURATION_MINUTES
    return minutes_to_time_str(end_mins)


def validate_slot_alignment(start_time_str: str) -> bool:
    """
    Validate that start_time is on a 30-minute boundary.
    Valid: 09:00, 09:30, 10:00 ... Invalid: 09:15, 10:10
    """
    start = time_from_str(start_time_str)
    return start.minute % SLOT_DURATION_MINUTES == 0


def validate_working_day(appointment_date: date, working_days: list[str]) -> bool:
    """Check if the appointment date falls on one of the doctor's working days."""
    day_name = appointment_date.strftime("%A")  # e.g., "Monday"
    return day_name in working_days


def validate_working_hours(
    start_time_str: str,
    end_time_str: str,
    working_start_str: str,
    working_end_str: str,
) -> bool:
    """
    Check that the appointment slot fits completely within working hours.
    The slot must satisfy: working_start <= start AND end <= working_end
    """
    slot_start = time_from_str(start_time_str)
    slot_end = time_from_str(end_time_str)
    work_start = time_from_str(working_start_str)
    work_end = time_from_str(working_end_str)
    return slot_start >= work_start and slot_end <= work_end


def check_appointment_conflict(
    requested_start: str,
    requested_end: str,
    existing_start: str,
    existing_end: str,
) -> bool:
    """
    Detect interval overlap using: existing_start < requested_end AND existing_end > requested_start.
    Returns True if there IS a conflict.
    Adjacent slots (10:00-10:30 and 10:30-11:00) do NOT conflict.
    """
    req_start = time_to_minutes(time_from_str(requested_start))
    req_end = time_to_minutes(time_from_str(requested_end))
    ex_start = time_to_minutes(time_from_str(existing_start))
    ex_end = time_to_minutes(time_from_str(existing_end))

    return ex_start < req_end and ex_end > req_start


def validate_appointment_in_future(appointment_date: date, start_time_str: str) -> bool:
    """Check that the appointment date+time is strictly in the future."""
    now = datetime.utcnow()
    start = time_from_str(start_time_str)
    appointment_dt = datetime.combine(appointment_date, start)
    return appointment_dt > now


def validate_status_transition(current_status: str, new_status: str) -> tuple[bool, str]:
    """
    Validate appointment status transition.
    Returns (is_valid, error_message).
    Allowed: scheduled→cancelled, scheduled→completed
    Terminal: cancelled, completed (no transitions from these)
    """
    transitions = {
        "scheduled": {"cancelled", "completed"},
        "cancelled": set(),
        "completed": set(),
    }

    allowed = transitions.get(current_status, set())
    if new_status not in allowed:
        if current_status in ("cancelled", "completed"):
            return False, f"Cannot change a {current_status} appointment."
        return False, f"Transition from '{current_status}' to '{new_status}' is not allowed."
    return True, ""


def get_available_slots(
    working_start_str: str,
    working_end_str: str,
    booked_slots: list[dict],
    target_date: Optional[date] = None,
) -> list[str]:
    """
    Generate all 30-minute slots within working hours,
    then remove slots that are booked (status=scheduled).
    Returns list of available start times as "HH:MM" strings.
    """
    work_start = time_to_minutes(time_from_str(working_start_str))
    work_end = time_to_minutes(time_from_str(working_end_str))

    all_slots = []
    current = work_start
    while current + SLOT_DURATION_MINUTES <= work_end:
        all_slots.append(minutes_to_time_str(current))
        current += SLOT_DURATION_MINUTES

    # Filter out booked slots
    booked_starts = {s["start_time"] for s in booked_slots if s.get("status") == "scheduled"}
    available = [s for s in all_slots if s not in booked_starts]

    # If target_date is today, filter out past slots
    if target_date and target_date == datetime.utcnow().date():
        now_mins = datetime.utcnow().hour * 60 + datetime.utcnow().minute
        available = [s for s in available if time_to_minutes(time_from_str(s)) > now_mins]

    return available
