"""Appointments router."""
import csv
import io
from datetime import date
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user, require_admin
from app.models.appointment import Appointment
from app.models.user import User
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentReschedule,
    AppointmentResponse,
)
from app.schemas.common import PaginatedResponse
from app.services import appointment_service

router = APIRouter(prefix="/api/v1/appointments", tags=["Appointments"])


@router.post(
    "",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Book an appointment",
    description=(
        "Admin can book for any patient. "
        "Patient can ONLY book for themselves — patient_id from JWT is enforced."
    ),
)
def create_appointment(
    data: AppointmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return appointment_service.create_appointment(db, data, current_user)


@router.get(
    "",
    response_model=PaginatedResponse[AppointmentResponse],
    summary="List appointments",
    description=(
        "Admin sees all. Patient sees only their own — "
        "server-side filtering on patient_id from JWT."
    ),
)
def list_appointments(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    patient_id: int | None = Query(None, description="[Admin only] Filter by patient ID"),
    doctor_id: int | None = Query(None),
    appointment_date: date | None = Query(None),
    status: str | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return appointment_service.list_appointments(
        db, current_user, page, page_size, patient_id, doctor_id, appointment_date, status
    )


@router.get(
    "/availability",
    summary="Get available slots for a doctor on a date",
    response_model=list[str],
)
def get_availability(
    doctor_id: int = Query(...),
    appointment_date: date = Query(...),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return appointment_service.get_available_slots_for_doctor(db, doctor_id, appointment_date)


@router.get(
    "/export.csv",
    summary="[Admin] Export appointments as CSV",
    description="Same filters as the list endpoint. Declared before /{appointment_id} so the path matches.",
)
def export_appointments_csv(
    patient_id: int | None = Query(None),
    doctor_id: int | None = Query(None),
    appointment_date: date | None = Query(None),
    status: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    q = db.query(Appointment)
    if patient_id is not None:
        q = q.filter(Appointment.patient_id == patient_id)
    if doctor_id is not None:
        q = q.filter(Appointment.doctor_id == doctor_id)
    if appointment_date is not None:
        q = q.filter(Appointment.appointment_date == appointment_date)
    if status is not None:
        q = q.filter(Appointment.status == status)

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ID", "Date", "Start", "End", "Patient", "Doctor", "Specialization", "Reason", "Status"])
    for a in q.order_by(Appointment.appointment_date, Appointment.start_time).all():
        w.writerow([
            a.id, a.appointment_date, a.start_time, a.end_time,
            _csv_safe(a.patient.full_name if a.patient else ""),
            _csv_safe(a.doctor.full_name if a.doctor else ""),
            a.doctor.specialization if a.doctor else "",
            _csv_safe(a.reason), a.status,
        ])
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="appointments_{date.today()}.csv"'},
    )


def _csv_safe(value: str) -> str:
    """Block CSV/Excel formula injection from user-entered text."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@router.get(
    "/{appointment_id}",
    response_model=AppointmentResponse,
    summary="Get appointment by ID",
    description="Admin can view any appointment. Patient can only view their own.",
)
def get_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return appointment_service.get_appointment_for_user(db, appointment_id, current_user)


@router.put(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
    summary="Reschedule an appointment",
    description="Re-runs all booking validations. Patient can only reschedule their own.",
)
def reschedule_appointment(
    appointment_id: int,
    data: AppointmentReschedule,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return appointment_service.reschedule_appointment(db, appointment_id, data, current_user)


@router.patch(
    "/{appointment_id}/cancel",
    response_model=AppointmentResponse,
    summary="Cancel an appointment",
    description="Patient can cancel their own. Admin can cancel any.",
)
def cancel_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return appointment_service.cancel_appointment(db, appointment_id, current_user)


@router.patch(
    "/{appointment_id}/complete",
    response_model=AppointmentResponse,
    summary="[Admin] Complete an appointment",
    description="Only admins can mark appointments as completed.",
)
def complete_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return appointment_service.complete_appointment(db, appointment_id, current_user)