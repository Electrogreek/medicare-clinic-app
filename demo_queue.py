"""LOCAL DEMO ONLY - fills TODAY's queue for Dr. Sarah Johnson so you can see the live queue card any time.

Run:  python demo_queue.py      then log in as john.doe@example.com / Patient@123
"""
from datetime import date, datetime, timedelta

from app.config import settings
from app.db import SessionLocal, init_db

if settings.APP_ENV == "production":
    raise SystemExit("Refusing to run on the production database.")

init_db()
from app.models.appointment import Appointment  # noqa: E402
from app.models.checkin import AppointmentCheckin  # noqa: E402
from app.models.user import User  # noqa: E402

with SessionLocal() as db:
    john = db.query(User).filter_by(email="john.doe@example.com").one()
    doc = db.query(User).filter_by(email="heart.sarah@clinic.com").one()
    others = db.query(User).filter(User.role == "patient", User.id != john.id).limit(3).all()

    old = db.query(Appointment.id).filter(  # start clean for today
        Appointment.appointment_date == date.today(), Appointment.doctor_id == doc.doctor_id
    ).all()
    ids = [i for (i,) in old]
    db.query(AppointmentCheckin).filter(AppointmentCheckin.appointment_id.in_(ids)).delete()
    db.query(Appointment).filter(Appointment.id.in_(ids)).delete()

    base = (datetime.now() - timedelta(hours=1)).replace(minute=0, second=0)
    appts = []
    for i, u in enumerate(others + [john]):  # john is last in line
        s = base + timedelta(minutes=30 * i)
        a = Appointment(patient_id=u.patient_id, doctor_id=doc.doctor_id, appointment_date=date.today(),
                        start_time=s.strftime("%H:%M"), end_time=(s + timedelta(minutes=30)).strftime("%H:%M"),
                        reason="General checkup", status="scheduled")
        db.add(a)
        appts.append(a)
    db.commit()

    utc = datetime.utcnow()
    appts[0].status, appts[0].updated_at = "completed", utc  # 1st patient done (took 18 min)
    db.add(AppointmentCheckin(appointment_id=appts[0].id, checked_in_at=utc - timedelta(minutes=22), started_at=utc - timedelta(minutes=18)))
    db.add(AppointmentCheckin(appointment_id=appts[1].id, checked_in_at=utc - timedelta(minutes=10), started_at=utc - timedelta(minutes=3)))  # 2nd with doctor now
    db.add(AppointmentCheckin(appointment_id=appts[3].id, checked_in_at=utc))  # john arrived
    db.commit()
    print("Today's queue ready:", [a.start_time for a in appts], "- john.doe is last.")
