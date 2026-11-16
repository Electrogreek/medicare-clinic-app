"""Today's queue — check in → in consult → done."""
from datetime import date, datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.business_rules import validate_status_transition
from app.core.exceptions import BusinessRuleError, ForbiddenError
from app.db import get_db
from app.dependencies import get_current_user
from app.models.appointment import Appointment
from app.models.checkin import AppointmentCheckin
from app.models.user import User
from app.schemas.appointment import AppointmentResponse
from app.services.appointment_service import get_appointment_for_user
from app.services.notify import notify_appointment

router = APIRouter(prefix="/api/v1/queue", tags=["Queue"])


def _staff(user: User) -> None:
    if user.role not in ("admin", "doctor"):
        raise ForbiddenError("Queue is available to staff only.")


def _queue_status(appt: Appointment, ci: AppointmentCheckin | None) -> str:
    if appt.status != "scheduled":
        return appt.status  # completed / cancelled
    if ci and ci.started_at:
        return "in_consult"
    if ci and ci.checked_in_at:
        return "checked_in"
    return "waiting"


def _get_checkin(db: Session, appt_id: int) -> AppointmentCheckin:
    ci = db.query(AppointmentCheckin).filter(AppointmentCheckin.appointment_id == appt_id).first()
    if ci is None:
        ci = AppointmentCheckin(appointment_id=appt_id)
        db.add(ci)
    return ci


def _todays_scheduled(db: Session, appointment_id: int, user: User) -> Appointment:
    appt = get_appointment_for_user(db, appointment_id, user)  # doctor ownership enforced
    if appt.appointment_date != date.today():
        raise BusinessRuleError(code="NOT_TODAY", message="Only today's appointments can be moved through the queue.")
    if appt.status != "scheduled":
        raise BusinessRuleError(code="INVALID_STATUS_TRANSITION", message=f"Appointment is already {appt.status}.")
    return appt


def _row(appt: Appointment, ci: AppointmentCheckin | None) -> dict:
    return {
        **AppointmentResponse.model_validate(appt).model_dump(mode="json"),
        "queue_status": _queue_status(appt, ci),
        "checked_in_at": ci.checked_in_at.isoformat() if ci and ci.checked_in_at else None,
        "started_at": ci.started_at.isoformat() if ci and ci.started_at else None,
    }


@router.get("/today", summary="Today's queue (doctor: own; admin: all or one doctor)")
def today_queue(
    doctor_id: int | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _staff(current_user)
    q = db.query(Appointment, AppointmentCheckin).outerjoin(
        AppointmentCheckin, AppointmentCheckin.appointment_id == Appointment.id
    ).filter(Appointment.appointment_date == date.today(), Appointment.status != "cancelled")
    if current_user.role == "doctor":
        q = q.filter(Appointment.doctor_id == current_user.doctor_id)
    elif doctor_id is not None:
        q = q.filter(Appointment.doctor_id == doctor_id)
    return [_row(a, ci) for a, ci in q.order_by(Appointment.start_time).all()]


@router.post("/{appointment_id}/check-in", summary="Mark patient as arrived")
def check_in(appointment_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _staff(current_user)
    appt = _todays_scheduled(db, appointment_id, current_user)
    ci = _get_checkin(db, appt.id)
    ci.checked_in_at = ci.checked_in_at or datetime.utcnow()
    db.commit()
    return _row(appt, ci)


@router.post("/{appointment_id}/start", summary="[Doctor] Start consultation")
def start(appointment_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role != "doctor":
        raise ForbiddenError("Only the doctor can start a consultation.")
    appt = _todays_scheduled(db, appointment_id, current_user)
    ci = _get_checkin(db, appt.id)
    now = datetime.utcnow()
    ci.checked_in_at = ci.checked_in_at or now
    ci.started_at = ci.started_at or now
    db.commit()
    return _row(appt, ci)


@router.post("/{appointment_id}/complete", summary="[Doctor] Finish consultation")
def complete(appointment_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role != "doctor":
        raise ForbiddenError("Only the doctor can finish a consultation here.")
    appt = get_appointment_for_user(db, appointment_id, current_user)
    if appt.appointment_date > date.today():
        raise BusinessRuleError(code="FUTURE_APPOINTMENT", message="Can't complete a future appointment.")
    ok, msg = validate_status_transition(appt.status, "completed")
    if not ok:
        raise BusinessRuleError(code="INVALID_STATUS_TRANSITION", message=msg)
    appt.status = "completed"
    appt.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(appt)
    notify_appointment(db, appt, "Visit completed", current_user)
    ci = db.query(AppointmentCheckin).filter(AppointmentCheckin.appointment_id == appt.id).first()
    return _row(appt, ci)