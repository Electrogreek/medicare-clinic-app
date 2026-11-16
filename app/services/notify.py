"""Create in-app notifications for appointment events."""
from sqlalchemy.orm import Session

from app.models.appointment import Appointment
from app.models.notification import Notification
from app.models.user import User


def notify_appointment(db: Session, appt: Appointment, event: str, actor: User | None = None) -> None:
    """Notify the appointment's patient, doctor and all admins (never the person who did it). Commits."""
    users = db.query(User).filter(
        User.is_active == True,  # noqa: E712
        (User.patient_id == appt.patient_id) | (User.doctor_id == appt.doctor_id) | (User.role == "admin"),
    ).all()
    patient = appt.patient.full_name if appt.patient else f"Patient #{appt.patient_id}"
    doctor = appt.doctor.full_name if appt.doctor else f"Doctor #{appt.doctor_id}"
    msg = f"{event}: {patient} with {doctor} on {appt.appointment_date:%d %b %Y} at {appt.start_time}"
    for u in users:
        if actor is None or u.id != actor.id:
            db.add(Notification(user_id=u.id, message=msg[:300]))
    db.commit()