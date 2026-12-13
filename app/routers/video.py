"""Video consultations. A scheduled visit can be switched to online; patient + doctor get a private room link.

Rooms open in a new tab (Jitsi Meet). The room name is random, so only the two people we hand it to can find it.
meet.jit.si (free) asks whoever opens the room FIRST to sign in with Google/GitHub — the doctor does this once.
For a real clinic, point VIDEO_BASE_URL at your own Jitsi server or 8x8 JaaS (env var, no code change).
"""
import json
import os
import secrets
from datetime import date, datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError, ForbiddenError
from app.db import get_db
from app.dependencies import get_current_user
from app.models.appointment import Appointment
from app.models.engagement import VideoVisit
from app.models.notification import Notification
from app.models.user import User
from app.services.appointment_service import get_appointment_for_user
from app.services.notify import notify_appointment

router = APIRouter(prefix="/api/v1/video", tags=["Video visits"])
VIDEO_BASE_URL = os.environ.get("VIDEO_BASE_URL", "https://meet.jit.si").rstrip("/")
OPENS_BEFORE = timedelta(minutes=15)
CLOSES_AFTER_END = timedelta(minutes=60)


def _participant(db: Session, appointment_id: int, user: User) -> Appointment:
    """Only the appointment's own patient or doctor — admins never join a consultation."""
    if user.role not in ("patient", "doctor"):
        raise ForbiddenError("Only the patient and the doctor can use the video visit.")
    return get_appointment_for_user(db, appointment_id, user)  # ownership enforced (403)


def _slot(appt: Appointment, field: str) -> datetime:
    return datetime.combine(appt.appointment_date, datetime.strptime(getattr(appt, field), "%H:%M").time())


@router.get("/mine", summary="Which of my upcoming appointments are video visits")
def mine(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(VideoVisit.appointment_id).join(Appointment, Appointment.id == VideoVisit.appointment_id) \
        .filter(Appointment.appointment_date >= date.today(), Appointment.status == "scheduled")
    if user.role == "patient":
        q = q.filter(Appointment.patient_id == user.patient_id)
    elif user.role == "doctor":
        q = q.filter(Appointment.doctor_id == user.doctor_id)
    else:
        return {"online": []}
    return {"online": [a for (a,) in q]}


@router.post("/{appointment_id}/online", summary="Switch a scheduled visit to a video call")
def make_online(appointment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    appt = _participant(db, appointment_id, user)
    if appt.status != "scheduled" or _slot(appt, "start_time") <= datetime.now():
        raise BusinessRuleError(code="NOT_SWITCHABLE", message="Only upcoming visits can be switched to video.")
    if db.query(VideoVisit).filter(VideoVisit.appointment_id == appt.id).first() is None:
        db.add(VideoVisit(appointment_id=appt.id, room=f"MediCare-{secrets.token_urlsafe(12)}"))
        db.commit()
        notify_appointment(db, appt, "Changed to a video visit", user)
    return {"appointment_id": appt.id, "online": True}


@router.delete("/{appointment_id}/online", summary="Switch back to an in-clinic visit")
def make_offline(appointment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    appt = _participant(db, appointment_id, user)
    v = db.query(VideoVisit).filter(VideoVisit.appointment_id == appt.id).first()
    if v is not None:
        if v.doctor_joined_at:
            raise BusinessRuleError(code="CALL_STARTED", message="The video call has already started.")
        db.delete(v)
        db.commit()
        notify_appointment(db, appt, "Changed back to a clinic visit", user)
    return {"appointment_id": appt.id, "online": False}


@router.get("/{appointment_id}/join", summary="Get the private video room link (opens 15 min before the slot)")
def join(appointment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    appt = _participant(db, appointment_id, user)
    v = db.query(VideoVisit).filter(VideoVisit.appointment_id == appt.id).first()
    if v is None:
        raise BusinessRuleError(code="NOT_ONLINE", message="This is an in-clinic visit.")
    if appt.status != "scheduled":
        raise BusinessRuleError(code="NOT_SCHEDULED", message=f"This visit is {appt.status}.")
    now, start = datetime.now(), _slot(appt, "start_time")
    if now < start - OPENS_BEFORE:
        opens = (start - OPENS_BEFORE).strftime("%d %b, %H:%M")
        raise BusinessRuleError(code="TOO_EARLY", message=f"The video room opens 15 minutes before your slot — at {opens}.")
    if now > _slot(appt, "end_time") + CLOSES_AFTER_END:
        raise BusinessRuleError(code="TOO_LATE", message="This video visit has ended.")

    if user.role == "doctor" and v.doctor_joined_at is None:
        v.doctor_joined_at = datetime.utcnow()
        patient = db.query(User).filter(User.patient_id == appt.patient_id, User.is_active == True).first()  # noqa: E712
        if patient:  # also pushed to their phone
            name = appt.doctor.full_name if appt.doctor else "Your doctor"
            db.add(Notification(user_id=patient.id, message=f"🎥 {name} is ready — join your video visit now."))
        db.commit()

    display = (appt.doctor.full_name if user.role == "doctor" else appt.patient.full_name) or "Guest"
    return {"url": f"{VIDEO_BASE_URL}/{v.room}#userInfo.displayName={quote(json.dumps(display))}"}