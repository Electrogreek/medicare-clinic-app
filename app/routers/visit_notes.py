"""Visit notes router — doctor writes, patient/admin read."""
from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError, ForbiddenError, NotFoundError
from app.db import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.models.visit_note import VisitNote
from app.schemas.visit_note import VisitNoteResponse, VisitNoteUpsert
from app.services.appointment_service import get_appointment_for_user
from app.services.notify import notify_appointment

router = APIRouter(prefix="/api/v1/appointments", tags=["Visit Notes"])


@router.get(
    "/{appointment_id}/notes",
    response_model=VisitNoteResponse,
    summary="Get visit notes / prescription",
    description="Admin: any. Doctor: own appointments. Patient: own appointments.",
)
def get_notes(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_appointment_for_user(db, appointment_id, current_user)  # ownership check
    note = db.query(VisitNote).filter(VisitNote.appointment_id == appointment_id).first()
    if not note:
        raise NotFoundError("Visit note for appointment", appointment_id)
    return note


@router.put(
    "/{appointment_id}/notes",
    response_model=VisitNoteResponse,
    summary="[Doctor] Create or update visit notes / prescription",
    description="Only the appointment's own doctor. Not allowed on cancelled appointments.",
)
def upsert_notes(
    appointment_id: int,
    data: VisitNoteUpsert,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "doctor":
        raise ForbiddenError("Only doctors can write visit notes.")
    appt = get_appointment_for_user(db, appointment_id, current_user)
    if appt.status == "cancelled":
        raise BusinessRuleError(
            code="APPOINTMENT_CANCELLED",
            message="Cannot add notes to a cancelled appointment.",
        )

    note = db.query(VisitNote).filter(VisitNote.appointment_id == appointment_id).first()
    is_new = note is None
    if is_new:
        note = VisitNote(appointment_id=appointment_id)
        db.add(note)
    note.diagnosis = data.diagnosis.strip()
    note.prescription = data.prescription.strip()
    note.notes = data.notes.strip()
    note.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(note)
    notify_appointment(db, appt, "Prescription added" if is_new else "Prescription updated", current_user)
    return note