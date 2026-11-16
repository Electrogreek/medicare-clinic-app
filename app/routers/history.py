"""Patient visit history — timeline of appointments with doctor's notes."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.db import get_db
from app.dependencies import get_current_user
from app.models.appointment import Appointment
from app.models.patient import Patient
from app.models.user import User
from app.models.visit_note import VisitNote

router = APIRouter(prefix="/api/v1/patients", tags=["Patient History"])


@router.get("/{patient_id}/history", summary="Visit history with notes and prescriptions")
def patient_history(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Access: admin; the patient themself; a doctor who has treated / is booked with them
    if current_user.role == "patient" and current_user.patient_id != patient_id:
        raise ForbiddenError("You can only view your own history.")
    if current_user.role == "doctor":
        linked = db.query(Appointment.id).filter(
            Appointment.patient_id == patient_id, Appointment.doctor_id == current_user.doctor_id
        ).first()
        if not linked:
            raise ForbiddenError("You can only view history of your own patients.")

    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise NotFoundError("Patient", patient_id)

    rows = (
        db.query(Appointment, VisitNote)
        .outerjoin(VisitNote, VisitNote.appointment_id == Appointment.id)
        .filter(Appointment.patient_id == patient_id)
        .order_by(Appointment.appointment_date.desc(), Appointment.start_time.desc())
        .all()
    )
    return {
        "patient": {
            "id": patient.id, "full_name": patient.full_name, "gender": patient.gender,
            "date_of_birth": patient.date_of_birth.isoformat(), "allergies": patient.allergies,
        },
        "visits": [{
            "id": a.id, "appointment_date": a.appointment_date.isoformat(),
            "start_time": a.start_time, "status": a.status, "reason": a.reason,
            "doctor": a.doctor.full_name if a.doctor else None,
            "specialization": a.doctor.specialization if a.doctor else None,
            "note": {"diagnosis": n.diagnosis, "prescription": n.prescription, "notes": n.notes} if n else None,
        } for a, n in rows],
    }