"""Dashboard router — statistics and summary views."""
from collections import Counter
from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user, require_admin
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.user import User
from app.schemas.appointment import AppointmentResponse
from app.core.exceptions import ForbiddenError, NotFoundError

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/admin", summary="[Admin] Admin dashboard statistics")
def admin_dashboard(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    today = date.today()
    return {
        "total_doctors": db.query(Doctor).count(),
        "active_doctors": db.query(Doctor).filter(Doctor.status == "active").count(),
        "total_patients": db.query(Patient).count(),
        "active_patients": db.query(Patient).filter(Patient.status == "active").count(),
        "today_appointments": db.query(Appointment).filter(Appointment.appointment_date == today).count(),
        "scheduled_appointments": db.query(Appointment).filter(Appointment.status == "scheduled").count(),
        "completed_appointments": db.query(Appointment).filter(Appointment.status == "completed").count(),
        "cancelled_appointments": db.query(Appointment).filter(Appointment.status == "cancelled").count(),
        "total_appointments": db.query(Appointment).count(),
    }


@router.get("/patient", summary="[Patient] Patient dashboard statistics")
def patient_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "patient":
        raise ForbiddenError("This endpoint is for patients only.")
    today = date.today()
    pid = current_user.patient_id
    patient = db.query(Patient).filter(Patient.id == pid).first()
    return {
        "patient_id": pid,
        "full_name": patient.full_name if patient else None,
        "upcoming_appointments": db.query(Appointment).filter(
            Appointment.patient_id == pid,
            Appointment.status == "scheduled",
            Appointment.appointment_date >= today,
        ).count(),
        "past_appointments": db.query(Appointment).filter(
            Appointment.patient_id == pid,
            Appointment.appointment_date < today,
        ).count(),
        "total_appointments": db.query(Appointment).filter(Appointment.patient_id == pid).count(),
        "completed_appointments": db.query(Appointment).filter(
            Appointment.patient_id == pid, Appointment.status == "completed"
        ).count(),
        "cancelled_appointments": db.query(Appointment).filter(
            Appointment.patient_id == pid, Appointment.status == "cancelled"
        ).count(),
    }


@router.get("/doctor", summary="[Doctor] Doctor dashboard statistics + upcoming appointments")
def doctor_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "doctor":
        raise ForbiddenError("This endpoint is for doctors only.")
    today = date.today()
    did = current_user.doctor_id
    doctor = db.query(Doctor).filter(Doctor.id == did).first()
    if not doctor:
        raise NotFoundError("Doctor", did)

    total = db.query(Appointment).filter(Appointment.doctor_id == did).count()
    scheduled = db.query(Appointment).filter(
        Appointment.doctor_id == did, Appointment.status == "scheduled"
    ).count()
    completed = db.query(Appointment).filter(
        Appointment.doctor_id == did, Appointment.status == "completed"
    ).count()
    cancelled = db.query(Appointment).filter(
        Appointment.doctor_id == did, Appointment.status == "cancelled"
    ).count()
    today_count = db.query(Appointment).filter(
        Appointment.doctor_id == did, Appointment.appointment_date == today
    ).count()
    upcoming = db.query(Appointment).filter(
        Appointment.doctor_id == did,
        Appointment.status == "scheduled",
        Appointment.appointment_date >= today,
    ).count()

    # Next 5 upcoming appointments with patient info
    next_appts = (
        db.query(Appointment)
        .filter(
            Appointment.doctor_id == did,
            Appointment.status == "scheduled",
            Appointment.appointment_date >= today,
        )
        .order_by(Appointment.appointment_date, Appointment.start_time)
        .limit(5)
        .all()
    )

    return {
        "doctor_id": did,
        "full_name": doctor.full_name,
        "specialization": doctor.specialization,
        "working_hours": f"{doctor.working_start_time} – {doctor.working_end_time}",
        "working_days": doctor.working_days_list,
        "status": doctor.status,
        "contact_number": doctor.contact_number,
        "total_appointments": total,
        "scheduled_appointments": scheduled,
        "completed_appointments": completed,
        "cancelled_appointments": cancelled,
        "today_appointments": today_count,
        "upcoming_appointments": upcoming,
        "next_appointments": [AppointmentResponse.model_validate(a) for a in next_appts],
    }


@router.get(
    "/schedule",
    response_model=list[AppointmentResponse],
    summary="[Admin] Daily schedule — all appointments for a selected date",
)
def daily_schedule(
    schedule_date: date = Query(..., description="Date in YYYY-MM-DD format"),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.services.appointment_service import get_daily_schedule
    return get_daily_schedule(db, schedule_date)


@router.get("/analytics", summary="[Admin] Monthly bookings, specialization and status breakdown")
def admin_analytics(
    months: int = Query(6, ge=1, le=24, description="Trend window in months, incl. current"),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    today = date.today()
    # month keys oldest → newest, e.g. ["2026-06", ..., "2026-11"]
    keys = []
    y, m = today.year, today.month
    for _i in range(months):
        keys.append(f"{y:04d}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    keys.reverse()
    first = date(int(keys[0][:4]), int(keys[0][5:]), 1)

    # ponytail: count in Python — DB-agnostic, no strftime dialect quirks
    counts = Counter(
        d.strftime("%Y-%m")
        for (d,) in db.query(Appointment.appointment_date)
        .filter(Appointment.appointment_date >= first)
        .all()
    )

    by_spec = (
        db.query(Doctor.specialization, func.count(Appointment.id))
        .join(Appointment, Appointment.doctor_id == Doctor.id)
        .group_by(Doctor.specialization)
        .order_by(func.count(Appointment.id).desc())
        .all()
    )
    by_status = db.query(Appointment.status, func.count(Appointment.id)).group_by(Appointment.status).all()

    return {
        "trend": [{"month": k, "count": counts.get(k, 0)} for k in keys],
        "by_specialization": [{"label": k, "count": v} for k, v in by_spec],
        "by_status": [{"label": k, "count": v} for k, v in by_status],
    }