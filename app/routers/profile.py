"""My profile (doctor / patient / admin) + change password."""
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, ValidationError
from app.core.security import hash_password, verify_password
from app.db import get_db
from app.dependencies import get_current_user
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.profile import DoctorProfile, PatientProfile
from app.models.review import Review
from app.models.user import User

router = APIRouter(prefix="/api/v1/profile", tags=["Profile"])


def _get_or_create(db: Session, model, **key):
    row = db.query(model).filter_by(**key).first()
    if row is None:
        row = model(**key)
        db.add(row)
        db.flush()
    return row


def _doctor_payload(db: Session, user: User) -> dict:
    d = db.query(Doctor).filter(Doctor.id == user.doctor_id).first()
    p = _get_or_create(db, DoctorProfile, doctor_id=d.id)
    avg, count = db.query(func.avg(Review.rating), func.count(Review.id)).filter(Review.doctor_id == d.id).one()
    done = Appointment.status == "completed"
    return {
        "role": "doctor", "email": user.email, "member_since": user.created_at.isoformat(),
        "full_name": d.full_name, "specialization": d.specialization, "contact_number": d.contact_number,
        "status": d.status, "working_start_time": d.working_start_time, "working_end_time": d.working_end_time,
        "working_days": d.working_days_list,
        "bio": p.bio, "qualifications": p.qualifications, "experience_years": p.experience_years,
        "languages": p.languages, "consultation_fee": p.consultation_fee,
        "stats": {
            "rating": round(float(avg), 1) if avg else None, "review_count": count,
            "patients_seen": db.query(func.count(func.distinct(Appointment.patient_id)))
                               .filter(Appointment.doctor_id == d.id, done).scalar(),
            "visits_completed": db.query(Appointment).filter(Appointment.doctor_id == d.id, done).count(),
        },
    }


def _patient_payload(db: Session, user: User) -> dict:
    pt = db.query(Patient).filter(Patient.id == user.patient_id).first()
    p = _get_or_create(db, PatientProfile, patient_id=pt.id)
    q = db.query(Appointment).filter(Appointment.patient_id == pt.id)
    return {
        "role": "patient", "email": pt.email, "member_since": pt.registration_date.isoformat(),
        "full_name": pt.full_name, "date_of_birth": pt.date_of_birth.isoformat(), "gender": pt.gender,
        "contact_number": pt.contact_number, "allergies": pt.allergies or "", "status": pt.status,
        "blood_group": p.blood_group, "height_cm": p.height_cm, "weight_kg": p.weight_kg,
        "emergency_name": p.emergency_name, "emergency_phone": p.emergency_phone, "address": p.address,
        "stats": {
            "visits_completed": q.filter(Appointment.status == "completed").count(),
            "upcoming": q.filter(Appointment.status == "scheduled", Appointment.appointment_date >= date.today()).count(),
            "doctors_seen": db.query(func.count(func.distinct(Appointment.doctor_id)))
                              .filter(Appointment.patient_id == pt.id, Appointment.status == "completed").scalar(),
        },
    }


@router.get("/me", summary="My full profile with stats")
def get_me(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role == "doctor":
        out = _doctor_payload(db, current_user)
    elif current_user.role == "patient":
        out = _patient_payload(db, current_user)
    else:
        out = {"role": "admin", "email": current_user.email, "member_since": current_user.created_at.isoformat()}
    db.commit()  # persists an auto-created empty profile row
    return out


class DoctorUpdate(BaseModel):
    contact_number: str = Field(..., min_length=7, max_length=20, pattern=r"^\+?[0-9 ()-]{7,20}$")
    bio: str = Field("", max_length=1000)
    qualifications: str = Field("", max_length=200)
    experience_years: Optional[int] = Field(None, ge=0, le=60)
    languages: str = Field("", max_length=120)
    consultation_fee: Optional[int] = Field(None, ge=0, le=100000)


class PatientUpdate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    contact_number: str = Field(..., min_length=7, max_length=20, pattern=r"^\+?[0-9 ()-]{7,20}$")
    allergies: str = Field("", max_length=500)
    blood_group: Literal["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"] = ""
    height_cm: Optional[int] = Field(None, ge=40, le=250)
    weight_kg: Optional[float] = Field(None, ge=2, le=350)
    emergency_name: str = Field("", max_length=100)
    emergency_phone: str = Field("", max_length=20, pattern=r"^$|^\+?[0-9 ()-]{7,20}$")
    address: str = Field("", max_length=250)


@router.put("/me/doctor", summary="[Doctor] Update my profile")
def update_doctor(data: DoctorUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role != "doctor":
        raise ForbiddenError("Only doctors can update a doctor profile.")
    d = db.query(Doctor).filter(Doctor.id == current_user.doctor_id).first()
    d.contact_number = data.contact_number.strip()
    d.updated_at = datetime.utcnow()
    p = _get_or_create(db, DoctorProfile, doctor_id=d.id)
    p.bio, p.qualifications, p.languages = data.bio.strip(), data.qualifications.strip(), data.languages.strip()
    p.experience_years, p.consultation_fee = data.experience_years, data.consultation_fee
    db.commit()
    return _doctor_payload(db, current_user)


@router.put("/me/patient", summary="[Patient] Update my profile")
def update_patient(data: PatientUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role != "patient":
        raise ForbiddenError("Only patients can update a patient profile.")
    pt = db.query(Patient).filter(Patient.id == current_user.patient_id).first()
    pt.full_name, pt.contact_number = data.full_name.strip(), data.contact_number.strip()
    pt.allergies = data.allergies.strip() or None
    pt.updated_at = datetime.utcnow()
    p = _get_or_create(db, PatientProfile, patient_id=pt.id)
    p.blood_group, p.height_cm, p.weight_kg = data.blood_group, data.height_cm, data.weight_kg
    p.emergency_name, p.emergency_phone, p.address = data.emergency_name.strip(), data.emergency_phone.strip(), data.address.strip()
    db.commit()
    return _patient_payload(db, current_user)


class PasswordChange(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


@router.post("/change-password", summary="Change my password")
def change_password(data: PasswordChange, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not verify_password(data.current_password, current_user.password_hash):
        raise ValidationError("Your current password is incorrect.", {"current_password": "Incorrect password"})
    if data.new_password == data.current_password:
        raise ValidationError("New password must be different from the current one.", {"new_password": "Same as current"})
    current_user.password_hash = hash_password(data.new_password)
    db.commit()
    return {"ok": True}