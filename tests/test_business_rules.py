"""Unit tests for core business rule functions — no HTTP, no DB."""
import pytest
from datetime import date, timedelta

from app.core.business_rules import (
    check_appointment_conflict,
    validate_working_day,
    validate_working_hours,
    validate_appointment_in_future,
    validate_slot_alignment,
    validate_status_transition,
    calculate_end_time,
    get_available_slots,
)


class TestConflictDetection:
    def test_no_conflict_adjacent_before(self):
        """09:30-10:00 adjacent to 10:00-10:30 — no conflict."""
        assert check_appointment_conflict("10:00", "10:30", "09:30", "10:00") is False

    def test_no_conflict_adjacent_after(self):
        """10:30-11:00 adjacent to 10:00-10:30 — no conflict."""
        assert check_appointment_conflict("10:30", "11:00", "10:00", "10:30") is False

    def test_conflict_exact_same_slot(self):
        """10:00-10:30 vs 10:00-10:30 — conflict."""
        assert check_appointment_conflict("10:00", "10:30", "10:00", "10:30") is True

    def test_conflict_partial_overlap_start(self):
        """09:45-10:15 vs 10:00-10:30 — conflict."""
        assert check_appointment_conflict("09:45", "10:15", "10:00", "10:30") is True

    def test_conflict_partial_overlap_end(self):
        """10:15-10:45 vs 10:00-10:30 — conflict."""
        assert check_appointment_conflict("10:15", "10:45", "10:00", "10:30") is True

    def test_conflict_contained(self):
        """10:05-10:25 contained within 10:00-10:30 — conflict."""
        assert check_appointment_conflict("10:05", "10:25", "10:00", "10:30") is True

    def test_conflict_containing(self):
        """09:45-10:45 contains 10:00-10:30 — conflict."""
        assert check_appointment_conflict("09:45", "10:45", "10:00", "10:30") is True

    def test_no_conflict_completely_before(self):
        """08:00-08:30 completely before 10:00-10:30 — no conflict."""
        assert check_appointment_conflict("08:00", "08:30", "10:00", "10:30") is False

    def test_no_conflict_completely_after(self):
        """11:00-11:30 completely after 10:00-10:30 — no conflict."""
        assert check_appointment_conflict("11:00", "11:30", "10:00", "10:30") is False


class TestWorkingDay:
    def test_monday_in_weekdays(self):
        monday = date(2026, 8, 10)  # A Monday
        assert validate_working_day(monday, ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]) is True

    def test_saturday_not_in_weekdays(self):
        saturday = date(2026, 8, 15)  # A Saturday
        assert validate_working_day(saturday, ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]) is False

    def test_saturday_in_weekend_schedule(self):
        saturday = date(2026, 8, 15)
        assert validate_working_day(saturday, ["Saturday", "Sunday"]) is True


class TestWorkingHours:
    def test_slot_within_hours(self):
        assert validate_working_hours("10:00", "10:30", "09:00", "17:00") is True

    def test_slot_at_start_boundary(self):
        assert validate_working_hours("09:00", "09:30", "09:00", "17:00") is True

    def test_slot_at_end_boundary(self):
        assert validate_working_hours("16:30", "17:00", "09:00", "17:00") is True

    def test_slot_before_start(self):
        assert validate_working_hours("08:00", "08:30", "09:00", "17:00") is False

    def test_slot_after_end(self):
        assert validate_working_hours("17:00", "17:30", "09:00", "17:00") is False

    def test_slot_crossing_end_boundary(self):
        assert validate_working_hours("16:45", "17:15", "09:00", "17:00") is False


class TestFutureValidation:
    def test_past_date_rejected(self):
        past = date.today() - timedelta(days=1)
        assert validate_appointment_in_future(past, "10:00") is False

    def test_future_date_accepted(self):
        future = date.today() + timedelta(days=1)
        assert validate_appointment_in_future(future, "10:00") is True


class TestSlotAlignment:
    def test_on_hour_valid(self):
        assert validate_slot_alignment("10:00") is True

    def test_on_half_hour_valid(self):
        assert validate_slot_alignment("10:30") is True

    def test_quarter_hour_invalid(self):
        assert validate_slot_alignment("10:15") is False

    def test_arbitrary_minute_invalid(self):
        assert validate_slot_alignment("10:10") is False


class TestStatusTransitions:
    def test_scheduled_to_cancelled_allowed(self):
        valid, msg = validate_status_transition("scheduled", "cancelled")
        assert valid is True

    def test_scheduled_to_completed_allowed(self):
        valid, msg = validate_status_transition("scheduled", "completed")
        assert valid is True

    def test_cancelled_to_completed_rejected(self):
        valid, msg = validate_status_transition("cancelled", "completed")
        assert valid is False
        assert "cancelled" in msg.lower()

    def test_completed_to_cancelled_rejected(self):
        valid, msg = validate_status_transition("completed", "cancelled")
        assert valid is False

    def test_completed_to_rescheduled_rejected(self):
        valid, msg = validate_status_transition("completed", "scheduled")
        assert valid is False

    def test_cancelled_to_rescheduled_rejected(self):
        valid, msg = validate_status_transition("cancelled", "scheduled")
        assert valid is False


class TestCalculateEndTime:
    def test_end_time_30_min_after(self):
        assert calculate_end_time("10:00") == "10:30"
        assert calculate_end_time("09:30") == "10:00"
        assert calculate_end_time("16:30") == "17:00"


class TestAvailableSlots:
    def test_all_slots_available_when_no_bookings(self):
        slots = get_available_slots("09:00", "11:00", [])
        assert "09:00" in slots
        assert "09:30" in slots
        assert "10:00" in slots
        assert "10:30" in slots
        assert len(slots) == 4

    def test_booked_slot_removed(self):
        booked = [{"start_time": "10:00", "status": "scheduled"}]
        slots = get_available_slots("09:00", "11:00", booked)
        assert "10:00" not in slots
        assert "09:00" in slots

    def test_cancelled_slot_stays_available(self):
        booked = [{"start_time": "10:00", "status": "cancelled"}]
        slots = get_available_slots("09:00", "11:00", booked)
        assert "10:00" in slots
