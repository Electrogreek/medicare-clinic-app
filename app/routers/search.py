"""Global search — admin: everything; doctor: own patients + own appointments."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError
from app.db import get_db
from app.dependencies import get_current_user
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.user import User

router = APIRouter(prefix="/api/v1/search", tags=["Search"])
LIMIT = 6


def _like(q: str) -> str:
    """Escape LIKE wildcards so user input can't match everything."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@router.get("", summary="Search patients, doctors and appointments")
def search(
    q: str = Query(..., min_length=2, max_length=60),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in ("admin", "doctor"):
        raise ForbiddenError("Search is available to staff only.")
    q = q.strip()
    pat = _like(q)
    is_doctor = current_user.role == "doctor"

    # Patients
    pq = db.query(Patient).filter(or_(
        Patient.full_name.ilike(pat, escape="\\"),
        Patient.email.ilike(pat, escape="\\"),
        Patient.contact_number.ilike(pat, escape="\\"),
    ))
    if is_doctor:  # only patients who have seen / are booked with this doctor
        pq = pq.filter(Patient.id.in_(
            db.query(Appointment.patient_id).filter(Appointment.doctor_id == current_user.doctor_id)
        ))
    patients = pq.order_by(Patient.full_name).limit(LIMIT).all()

    # Doctors (admin only)
    doctors = [] if is_doctor else (
        db.query(Doctor)
        .filter(or_(Doctor.full_name.ilike(pat, escape="\\"), Doctor.specialization.ilike(pat, escape="\\")))
        .order_by(Doctor.full_name).limit(LIMIT).all()
    )

    # Appointments: by #id, patient name or reason
    aq = db.query(Appointment).join(Patient, Patient.id == Appointment.patient_id)
    conds = [Patient.full_name.ilike(pat, escape="\\"), Appointment.reason.ilike(pat, escape="\\")]
    if q.lstrip("#").isdigit():
        conds.append(Appointment.id == int(q.lstrip("#")))
    aq = aq.filter(or_(*conds))
    if is_doctor:
        aq = aq.filter(Appointment.doctor_id == current_user.doctor_id)
    appts = aq.order_by(Appointment.appointment_date.desc()).limit(LIMIT).all()

    return {
        "patients": [{"id": p.id, "full_name": p.full_name, "email": p.email} for p in patients],
        "doctors": [{"id": d.id, "full_name": d.full_name, "specialization": d.specialization} for d in doctors],
        "appointments": [{
            "id": a.id, "patient_id": a.patient_id,
            "appointment_date": a.appointment_date.isoformat(), "start_time": a.start_time,
            "patient": a.patient.full_name if a.patient else None,
            "doctor": a.doctor.full_name if a.doctor else None,
            "status": a.status,
        } for a in appts],
    }