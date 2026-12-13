"""Today's queue — check in → in consult → done. Patients see their live position + ETA."""
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.business_rules import SLOT_DURATION_MINUTES, validate_status_transition
from app.core.exceptions import BusinessRuleError, ForbiddenError
from app.db import get_db
from app.dependencies import get_current_user
from app.models.appointment import Appointment
from app.models.checkin import AppointmentCheckin
from app.models.doctor import Doctor
from app.models.notification import Notification
from app.models.user import User
from app.schemas.appointment import AppointmentResponse
from app.services.appointment_service import get_appointment_for_user
from app.services.notify import notify_appointment

router = APIRouter(prefix="/api/v1/queue", tags=["Queue"])


def _staff(user: User) -> None:
    if user.role not in ("admin", "doctor", "clinic_admin"):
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
    if user.role == "clinic_admin" and (appt.doctor is None or appt.doctor.clinic_id != user.clinic_id):
        raise ForbiddenError("This appointment belongs to another clinic.")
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


def _doctor_day(db: Session, doctor_id: int) -> list[tuple[Appointment, AppointmentCheckin | None]]:
    """Today's non-cancelled appointments for one doctor, in slot order."""
    return db.query(Appointment, AppointmentCheckin).outerjoin(
        AppointmentCheckin, AppointmentCheckin.appointment_id == Appointment.id
    ).filter(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_date == date.today(),
        Appointment.status != "cancelled",
    ).order_by(Appointment.start_time).all()


def _avg_consult_minutes(day: list[tuple[Appointment, AppointmentCheckin | None]]) -> int:
    """Real average from today's finished consults (start → complete); slot length until we have data."""
    mins = [
        (a.updated_at - ci.started_at).total_seconds() / 60
        for a, ci in day if a.status == "completed" and ci and ci.started_at
    ]
    if not mins:
        return SLOT_DURATION_MINUTES
    return max(5, min(60, round(sum(mins) / len(mins))))  # clamp outliers (forgot to press Done etc.)


def _live_status(appt: Appointment, day: list[tuple[Appointment, AppointmentCheckin | None]]) -> dict:
    """Patient-safe view: counts only, never other patients' names."""
    mine = next(ci for a, ci in day if a.id == appt.id)
    pending = [(a, ci) for a, ci in day if a.status == "scheduled"]
    ahead = [a for a, _ in pending if a.start_time < appt.start_time]
    serving = next((a for a, ci in pending if ci and ci.started_at), None)
    avg = _avg_consult_minutes(day)
    now = datetime.now()
    slot = datetime.combine(date.today(), datetime.strptime(appt.start_time, "%H:%M").time())
    est = max(now + timedelta(minutes=len(ahead) * avg), slot)  # never earlier than the booked slot
    return {
        "appointment_id": appt.id,
        "doctor_name": appt.doctor.full_name if appt.doctor else "",
        "specialization": appt.doctor.specialization if appt.doctor else "",
        "start_time": appt.start_time,
        "queue_status": _queue_status(appt, mine),
        "people_ahead": len(ahead),
        "now_serving": serving.start_time if serving else None,
        "avg_consult_minutes": avg,
        "estimated_start": est.strftime("%H:%M"),
        "wait_minutes": max(0, round((est - now).total_seconds() / 60)),
        "running_late_minutes": max(0, round((est - slot).total_seconds() / 60)),
    }


def _notify_next(db: Session, doctor_id: int, started: Appointment) -> None:
    """Tell the next patient in line to get ready (in-app notification)."""
    nxt = next((a for a, ci in _doctor_day(db, doctor_id)
                if a.status == "scheduled" and a.start_time > started.start_time and not (ci and ci.started_at)), None)
    if nxt is None:
        return
    user = db.query(User).filter(User.patient_id == nxt.patient_id, User.is_active == True).first()  # noqa: E712
    if user:
        db.add(Notification(user_id=user.id, message=f"You're next with {started.doctor.full_name} — please be at the clinic."[:300]))
        db.commit()


@router.get("/my-today", summary="[Patient] Live position + estimated start for today's visits")
def my_today(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role != "patient":
        raise ForbiddenError("Live queue tracking is for patient accounts.")
    mine = db.query(Appointment).filter(
        Appointment.patient_id == current_user.patient_id,
        Appointment.appointment_date == date.today(),
        Appointment.status == "scheduled",
    ).order_by(Appointment.start_time).all()
    return [_live_status(a, _doctor_day(db, a.doctor_id)) for a in mine]


@router.get("/today", summary="Today's queue (doctor: own; clinic admin: own clinic; admin: all or one doctor)")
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
    elif current_user.role == "clinic_admin":
        q = q.join(Doctor, Doctor.id == Appointment.doctor_id).filter(Doctor.clinic_id == current_user.clinic_id)
        if doctor_id is not None:
            q = q.filter(Appointment.doctor_id == doctor_id)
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
    first_start = ci.started_at is None
    ci.started_at = ci.started_at or now
    db.commit()
    if first_start:
        _notify_next(db, appt.doctor_id, appt)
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