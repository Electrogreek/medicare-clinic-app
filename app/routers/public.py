"""Public website API — no login needed. Exposes only non-sensitive data."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationError
from app.db import get_db
from app.models.appointment import Appointment
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.enquiry import Enquiry
from app.models.patient import Patient
from app.models.review import Review
from app.models.profile import DoctorProfile
from app.services.appointment_service import get_available_slots_for_doctor

router = APIRouter(prefix="/api/v1/public", tags=["Public"])


def rating_map(db: Session) -> dict[int, tuple[float, int]]:
    """doctor_id → (average rating, review count)."""
    rows = db.query(Review.doctor_id, func.avg(Review.rating), func.count(Review.id)).group_by(Review.doctor_id).all()
    return {d: (round(float(avg), 1), n) for d, avg, n in rows}


@router.get("/stats", summary="Headline numbers for the home page")
def stats(db: Session = Depends(get_db)):
    avg = db.query(func.avg(Review.rating)).scalar()
    return {
        "doctors": db.query(Doctor).filter(Doctor.status == "active").count(),
        "specialties": db.query(Doctor.specialization).filter(Doctor.status == "active").distinct().count(),
        "patients": db.query(Patient).count(),
        "visits": db.query(Appointment).filter(Appointment.status == "completed").count(),
        "avg_rating": round(float(avg), 1) if avg else None,
    }


def next_available(db: Session, doctor_id: int, days: int = 14) -> dict | None:
    """First free slot in the next `days` days (skips non-working days, leave, booked slots)."""
    today = date.today()
    for i in range(days):
        day = today + timedelta(days=i)
        slots = get_available_slots_for_doctor(db, doctor_id, day)
        if slots:
            return {"date": day.isoformat(), "time": slots[0]}
    return None


@router.get("/doctors", summary="Active doctors with ratings + next free slot (no contact details)")
def doctors(clinic: str | None = Query(None, max_length=60, description="Only this clinic (slug)"),
            db: Session = Depends(get_db)):
    ratings = rating_map(db)
    prof = {p.doctor_id: p for p in db.query(DoctorProfile).all()}
    q = db.query(Doctor).filter(Doctor.status == "active")
    if clinic:
        q = q.join(Clinic, Clinic.id == Doctor.clinic_id).filter(Clinic.slug == clinic)
    docs = q.order_by(Doctor.specialization, Doctor.full_name).all()
    return [{
        "id": d.id, "full_name": d.full_name, "specialization": d.specialization,
        "working_start_time": d.working_start_time, "working_end_time": d.working_end_time,
        "working_days": d.working_days_list,
        "rating": ratings.get(d.id, (None, 0))[0], "review_count": ratings.get(d.id, (None, 0))[1],
        "next_available": next_available(db, d.id),
        "experience_years": prof[d.id].experience_years if d.id in prof else None,
        "consultation_fee": prof[d.id].consultation_fee if d.id in prof else None,
        "qualifications": prof[d.id].qualifications if d.id in prof else "",
        "clinic": d.clinic.name if d.clinic else "", "clinic_slug": d.clinic.slug if d.clinic else "",
        "clinic_city": d.clinic.city if d.clinic else "",
    } for d in docs]


@router.get("/reviews", summary="Latest written reviews for the home page")
def latest_reviews(db: Session = Depends(get_db)):
    rows = (
        db.query(Review, Doctor.full_name, Patient.full_name)
        .join(Doctor, Doctor.id == Review.doctor_id)
        .join(Patient, Patient.id == Review.patient_id)
        .filter(Review.comment != "", Review.rating >= 4)
        .order_by(Review.created_at.desc()).limit(3).all()
    )
    # privacy: first name + initial only
    def short(name: str) -> str:
        parts = name.split()
        return parts[0] + (f" {parts[-1][0]}." if len(parts) > 1 else "")
    return [{"rating": r.rating, "comment": r.comment, "doctor": doc, "patient": short(pat)} for r, doc, pat in rows]


class EnquiryIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    phone: str = Field("", max_length=20)
    message: str = Field(..., min_length=10, max_length=1000)
    website: str = Field("", max_length=200)  # honeypot: real users never fill this


@router.post("/enquiries", status_code=201, summary="Contact form")
def create_enquiry(data: EnquiryIn, db: Session = Depends(get_db)):
    if data.website:  # bot filled the hidden field — pretend success, store nothing
        return {"ok": True}
    if db.query(Enquiry).filter(Enquiry.email == data.email, Enquiry.is_handled == False).count() >= 3:  # noqa: E712
        raise ValidationError("You already have open enquiries. We'll be in touch soon.")
    db.add(Enquiry(name=data.name.strip(), email=data.email, phone=data.phone.strip(), message=data.message.strip()))
    db.commit()
    return {"ok": True}