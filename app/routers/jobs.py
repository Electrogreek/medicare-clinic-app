"""Scheduled jobs, triggered from outside (cron-job.org) because Render's free tier has no cron.

cron-job.org → every 15 min → POST https://<site>/api/v1/jobs/reminders  with header  X-Cron-Key: <CRON_SECRET>
"""
import hmac
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import ForbiddenError
from app.db import get_db
from app.models.appointment import Appointment
from app.models.engagement import AppointmentReminder
from app.models.notification import Notification
from app.models.user import User
from app.services import whatsapp

router = APIRouter(prefix="/api/v1/jobs", tags=["Jobs"])


def _check_key(key: str | None) -> None:
    if not settings.CRON_SECRET or not key or not hmac.compare_digest(key, settings.CRON_SECRET):
        raise ForbiddenError("Invalid job key.")


def _due_kind(appt: Appointment, now: datetime) -> str | None:
    start = datetime.combine(appt.appointment_date, datetime.strptime(appt.start_time, "%H:%M").time())
    left = start - now
    if timedelta(0) < left <= timedelta(hours=2):
        return "soon"
    if timedelta(hours=2) < left <= timedelta(hours=24):
        # just booked? they already know — skip the day-before nudge
        return None if datetime.utcnow() - appt.created_at < timedelta(hours=1) else "day"
    return None


@router.post("/reminders", summary="[Cron] Send day-before and 2-hours-before reminders (push + WhatsApp)")
def send_reminders(x_cron_key: str | None = Header(None), db: Session = Depends(get_db)):
    _check_key(x_cron_key)
    now = datetime.now()  # clinic local time (TZ env)
    appts = db.query(Appointment).filter(
        Appointment.status == "scheduled",
        Appointment.appointment_date.in_([date.today(), date.today() + timedelta(days=1)]),
    ).all()
    done = {(r.appointment_id, r.kind) for r in db.query(AppointmentReminder).filter(
        AppointmentReminder.appointment_id.in_([a.id for a in appts] or [0])
    )}

    sent = whatsapp_sent = 0
    for a in appts:
        kind = _due_kind(a, now)
        if kind is None or (a.id, kind) in done:
            continue
        user = db.query(User).filter(User.patient_id == a.patient_id, User.is_active == True).first()  # noqa: E712
        when = ("today" if a.appointment_date == now.date() else "tomorrow") + f" at {a.start_time}"
        doctor = a.doctor.full_name if a.doctor else "your doctor"
        if user:
            db.add(Notification(user_id=user.id, message=f"⏰ Reminder: {doctor} {when}."))  # also pushed to phone
        if a.patient and whatsapp.send_reminder(
            a.patient.contact_number,
            [a.patient.full_name.split()[0], doctor, f"{a.appointment_date:%d %b}", a.start_time],
        ):
            whatsapp_sent += 1
        db.add(AppointmentReminder(appointment_id=a.id, kind=kind))
        db.commit()  # per appointment: a crash halfway never re-sends the ones already done
        sent += 1
    return {"reminders": sent, "whatsapp": whatsapp_sent}