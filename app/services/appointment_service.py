"""Appointment service — booking, rescheduling, cancellation, completion."""
import math
from datetime import date, datetime
from sqlalchemy.orm import Session

from app.core.business_rules import (
    calculate_end_time,
    check_appointment_conflict,
    validate_appointment_in_future,
    validate_status_transition,
    validate_working_day,
    validate_working_hours,
)
from app.core.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.leave import DoctorLeave
from app.models.patient import Patient
from app.models.user import User
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentReschedule,
    AppointmentResponse,
)
from app.schemas.common import PaginatedResponse
from app.services.notify import notify_appointment


def _enforce_no_conflict(
    db: Session,
    doctor_id: int,
    appointment_date: date,
    start_time: str,
    end_time: str,
    exclude_id: int | None = None,
) -> None:
    """
    Query scheduled appointments for the doctor on the given date.
    Raises ConflictError if any overlap is detected.
    exclude_id: skip the appointment with this ID (used during reschedule).
    """
    query = db.query(Appointment).filter(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_date == appointment_date,
        Appointment.status == "scheduled",
    )
    if exclude_id is not None:
        query = query.filter(Appointment.id != exclude_id)

    existing = query.all()
    for appt in existing:
        if check_appointment_conflict(start_time, end_time, appt.start_time, appt.end_time):
            raise ConflictError(
                code="APPOINTMENT_CONFLICT",
                message="Doctor already has an appointment in the requested time slot.",
                details={},
            )


def _validate_booking_rules(
    db: Session,
    doctor: Doctor,
    patient: Patient,
    appointment_date: date,
    start_time: str,
) -> str:
    """
    Run all booking validation rules. Returns calculated end_time.
    Raises appropriate errors on violation.
    """
    # Doctor must be active
    if doctor.status != "active":
        raise BusinessRuleError(
            code="DOCTOR_INACTIVE",
            message="The selected doctor is not currently active.",
        )
    # Patient must be active
    if patient.status != "active":
        raise BusinessRuleError(
            code="PATIENT_INACTIVE",
            message="Appointments cannot be booked for inactive patients.",
        )
    # Must be in the future
    if not validate_appointment_in_future(appointment_date, start_time):
        raise BusinessRuleError(
            code="PAST_APPOINTMENT",
            message="Appointment date and time must be in the future.",
        )
    # Must be on a working day
    if not validate_working_day(appointment_date, doctor.working_days_list):
        day_name = appointment_date.strftime("%A")
        raise BusinessRuleError(
            code="NON_WORKING_DAY",
            message=f"Dr. {doctor.full_name} does not work on {day_name}s.",
        )
    # Doctor on leave that day
    if db.query(DoctorLeave).filter(
        DoctorLeave.doctor_id == doctor.id, DoctorLeave.leave_date == appointment_date
    ).first():
        raise BusinessRuleError(
            code="DOCTOR_ON_LEAVE",
            message=f"Dr. {doctor.full_name} is on leave on {appointment_date:%d %b %Y}. Please pick another day.",
        )
    # Calculate end time
    end_time = calculate_end_time(start_time)

    # Must fit within working hours
    if not validate_working_hours(
        start_time, end_time, doctor.working_start_time, doctor.working_end_time
    ):
        raise BusinessRuleError(
            code="OUTSIDE_WORKING_HOURS",
            message=(
                f"The requested slot {start_time}–{end_time} is outside "
                f"Dr. {doctor.full_name}'s working hours "
                f"({doctor.working_start_time}–{doctor.working_end_time})."
            ),
        )
    return end_time


def create_appointment(
    db: Session,
    data: AppointmentCreate,
    current_user: User,
) -> Appointment:
    """
    Book an appointment.
    - Admin can book for any patient (patient_id from request body).
    - Patient can ONLY book for themselves (patient_id derived from JWT).
    """
    # SECURITY: for patient role, override patient_id with the one from JWT
    if current_user.role == "patient":
        if data.patient_id != current_user.patient_id:
            raise ForbiddenError(
                "Patients can only book appointments for themselves."
            )
        effective_patient_id = current_user.patient_id
    else:
        effective_patient_id = data.patient_id

    # Fetch entities
    doctor = db.query(Doctor).filter(Doctor.id == data.doctor_id).first()
    if not doctor:
        raise NotFoundError("Doctor", data.doctor_id)

    patient = db.query(Patient).filter(Patient.id == effective_patient_id).first()
    if not patient:
        raise NotFoundError("Patient", effective_patient_id)

    end_time = _validate_booking_rules(db, doctor, patient, data.appointment_date, data.start_time)
    _enforce_no_conflict(db, data.doctor_id, data.appointment_date, data.start_time, end_time)

    appointment = Appointment(
        patient_id=effective_patient_id,
        doctor_id=data.doctor_id,
        appointment_date=data.appointment_date,
        start_time=data.start_time,
        end_time=end_time,
        reason=data.reason,
        status="scheduled",
    )
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    notify_appointment(db, appointment, "Appointment booked", current_user)
    return appointment


def get_appointment_or_404(db: Session, appointment_id: int) -> Appointment:
    """Fetch an appointment by ID or raise 404."""
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise NotFoundError("Appointment", appointment_id)
    return appt


def list_appointments(
    db: Session,
    current_user: User,
    page: int = 1,
    page_size: int = 10,
    patient_id: int | None = None,
    doctor_id: int | None = None,
    appointment_date: date | None = None,
    status: str | None = None,
) -> PaginatedResponse[AppointmentResponse]:
    """
    List appointments.
    - Admin sees all; can filter by patient/doctor/date/status.
    - Patient sees ONLY their own appointments (patient_id from JWT, never from query param).
    """
    page_size = min(page_size, 100)
    query = db.query(Appointment)

    # SECURITY: patient always filtered to their own records
    if current_user.role == "patient":
        query = query.filter(Appointment.patient_id == current_user.patient_id)
    elif patient_id is not None:
        query = query.filter(Appointment.patient_id == patient_id)

    # SECURITY: doctor always filtered to their own schedule (was client-side only)
    if current_user.role == "doctor":
        query = query.filter(Appointment.doctor_id == current_user.doctor_id)
    elif doctor_id is not None:
        query = query.filter(Appointment.doctor_id == doctor_id)

    if appointment_date is not None:
        query = query.filter(Appointment.appointment_date == appointment_date)
    if status is not None:
        query = query.filter(Appointment.status == status)

    query = query.order_by(Appointment.appointment_date, Appointment.start_time)
    total = query.count()
    appointments = query.offset((page - 1) * page_size).limit(page_size).all()

    return PaginatedResponse(
        items=[AppointmentResponse.model_validate(a) for a in appointments],
        page=page,
        page_size=page_size,
        total=total,
        pages=math.ceil(total / page_size) if total > 0 else 0,
    )


def get_appointment_for_user(db: Session, appointment_id: int, current_user: User) -> Appointment:
    """
    Fetch appointment, enforcing ownership for patients.
    Returns 403 (not 404) for ownership violations.
    """
    appt = get_appointment_or_404(db, appointment_id)
    if current_user.role == "patient" and appt.patient_id != current_user.patient_id:
        raise ForbiddenError(
            "You are not authorized to access this appointment."
        )
    if current_user.role == "doctor" and appt.doctor_id != current_user.doctor_id:
        raise ForbiddenError(
            "You are not authorized to access this appointment."
        )
    return appt


def reschedule_appointment(
    db: Session,
    appointment_id: int,
    data: AppointmentReschedule,
    current_user: User,
) -> Appointment:
    """Reschedule a scheduled appointment. Re-runs all booking validations."""
    appt = get_appointment_for_user(db, appointment_id, current_user)

    # Status transition check
    if appt.status != "scheduled":
        valid, msg = validate_status_transition(appt.status, "scheduled")
        raise BusinessRuleError(
            code="INVALID_STATUS_TRANSITION",
            message=f"Cannot reschedule a {appt.status} appointment.",
        )

    doctor = db.query(Doctor).filter(Doctor.id == appt.doctor_id).first()
    patient = db.query(Patient).filter(Patient.id == appt.patient_id).first()

    end_time = _validate_booking_rules(
        db, doctor, patient, data.appointment_date, data.start_time
    )
    # Exclude current appointment from conflict check (don't conflict with itself)
    _enforce_no_conflict(
        db, appt.doctor_id, data.appointment_date, data.start_time, end_time,
        exclude_id=appointment_id,
    )

    appt.appointment_date = data.appointment_date
    appt.start_time = data.start_time
    appt.end_time = end_time
    if data.reason:
        appt.reason = data.reason
    appt.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(appt)
    notify_appointment(db, appt, "Appointment rescheduled", current_user)
    return appt


def cancel_appointment(
    db: Session, appointment_id: int, current_user: User
) -> Appointment:
    """Cancel a scheduled appointment."""
    appt = get_appointment_for_user(db, appointment_id, current_user)

    is_valid, msg = validate_status_transition(appt.status, "cancelled")
    if not is_valid:
        raise BusinessRuleError(code="INVALID_STATUS_TRANSITION", message=msg)

    appt.status = "cancelled"
    appt.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(appt)
    notify_appointment(db, appt, "Appointment cancelled", current_user)
    return appt


def complete_appointment(
    db: Session, appointment_id: int, current_user: User
) -> Appointment:
    """Mark an appointment as completed. Admin only."""
    if current_user.role != "admin":
        raise ForbiddenError("Only administrators can mark appointments as completed.")

    appt = get_appointment_or_404(db, appointment_id)
    is_valid, msg = validate_status_transition(appt.status, "completed")
    if not is_valid:
        raise BusinessRuleError(code="INVALID_STATUS_TRANSITION", message=msg)

    appt.status = "completed"
    appt.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(appt)
    notify_appointment(db, appt, "Visit completed", current_user)
    return appt


def get_daily_schedule(
    db: Session, schedule_date: date
) -> list[AppointmentResponse]:
    """Admin: get all appointments for a specific date, ordered by start time."""
    appointments = (
        db.query(Appointment)
        .filter(Appointment.appointment_date == schedule_date)
        .order_by(Appointment.start_time)
        .all()
    )
    return [AppointmentResponse.model_validate(a) for a in appointments]


def get_available_slots_for_doctor(
    db: Session, doctor_id: int, target_date: date
) -> list[str]:
    """Return available 30-min slots for a doctor on a given date."""
    from app.core.business_rules import get_available_slots

    doctor = db.query(Doctor).filter(Doctor.id == doctor_id).first()
    if not doctor:
        raise NotFoundError("Doctor", doctor_id)

    # Check working day and leave
    if not validate_working_day(target_date, doctor.working_days_list):
        return []
    if db.query(DoctorLeave).filter(DoctorLeave.doctor_id == doctor_id, DoctorLeave.leave_date == target_date).first():
        return []

    booked = (
        db.query(Appointment)
        .filter(
            Appointment.doctor_id == doctor_id,
            Appointment.appointment_date == target_date,
            Appointment.status == "scheduled",
        )
        .all()
    )
    booked_slots = [{"start_time": a.start_time, "status": a.status} for a in booked]

    return get_available_slots(
        doctor.working_start_time,
        doctor.working_end_time,
        booked_slots,
        target_date,
    )