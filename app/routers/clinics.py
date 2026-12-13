"""Multi-clinic SaaS: clinic sign-up, public clinic page, clinic admin console, Pro plan billing.

Security model: a clinic_admin only ever touches rows whose doctor.clinic_id == their clinic_id.
Every query below goes through _my_doctor / _my_appt / Doctor.clinic_id filters. Older routers are
closed to clinic admins entirely (see block_clinic_admin in main.py).
"""
import hashlib
import hmac
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.core.business_rules import time_from_str, validate_status_transition
from app.core.exceptions import BusinessRuleError, ForbiddenError, NotFoundError, ValidationError
from app.core.security import create_access_token, hash_password
from app.db import get_db
from app.dependencies import require_admin, require_clinic_admin
from app.models.appointment import Appointment
from app.models.clinic import PRO_DAYS, PRO_PRICE_RUPEES, Clinic, ClinicPayment
from app.models.doctor import Doctor
from app.models.engagement import Payment
from app.models.profile import DoctorProfile
from app.models.user import User
from app.routers.payments import create_razorpay_order
from app.schemas.doctor import CONTACT_PATTERN, VALID_DAYS, VALID_SPECIALIZATIONS
from app.services.notify import notify_appointment

public_router = APIRouter(prefix="/api/v1/clinics", tags=["Clinics (public)"])
router = APIRouter(prefix="/api/v1/clinic", tags=["Clinic admin"])


# ── helpers ──────────────────────────────────────────────────

def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50] or "clinic"


def _unique_slug(db: Session, name: str) -> str:
    base, n = _slugify(name), 1
    slug = base
    while db.query(Clinic.id).filter(Clinic.slug == slug).first():
        n += 1
        slug = f"{base}-{n}"
    return slug


def _clean_phone(v: str) -> str:
    v = re.sub(r"[\s-]", "", v)
    if not CONTACT_PATTERN.match(v):
        raise ValueError("Enter a valid phone number (10–15 digits).")
    return v


def _clinic(db: Session, user: User) -> Clinic:
    c = db.query(Clinic).filter(Clinic.id == user.clinic_id).first()
    if c is None or not c.is_active:
        raise ForbiddenError("This clinic is not active.")
    return c


def _my_doctor(db: Session, user: User, doctor_id: int) -> Doctor:
    d = db.query(Doctor).filter(Doctor.id == doctor_id).first()
    if d is None or d.clinic_id != user.clinic_id:
        raise NotFoundError("Doctor", doctor_id)  # 404, never reveal other clinics' doctors
    return d


def _my_appt(db: Session, user: User, appointment_id: int) -> Appointment:
    a = db.query(Appointment).join(Doctor, Doctor.id == Appointment.doctor_id).filter(
        Appointment.id == appointment_id, Doctor.clinic_id == user.clinic_id).first()
    if a is None:
        raise NotFoundError("Appointment", appointment_id)
    return a


def _clinic_out(c: Clinic, db: Session) -> dict:
    doctors = db.query(Doctor).filter(Doctor.clinic_id == c.id, Doctor.status == "active").count()
    return {
        "id": c.id, "name": c.name, "slug": c.slug, "city": c.city, "address": c.address, "phone": c.phone,
        "public_path": f"/c/{c.slug}", "is_pro": c.is_pro,
        "pro_until": c.pro_until.isoformat() if c.pro_until else None,
        "doctor_limit": c.doctor_limit, "doctor_count": doctors,
        "pro_price": PRO_PRICE_RUPEES, "payments_enabled": settings.payments_enabled,
    }


# ── public ───────────────────────────────────────────────────

class SignupIn(BaseModel):
    clinic_name: str = Field(..., min_length=3, max_length=120)
    city: str = Field(..., min_length=2, max_length=60)
    phone: str
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)
    website: str = Field("", max_length=200)  # honeypot: humans never fill this

    _phone = field_validator("phone")(lambda v: _clean_phone(v))


@public_router.post("/signup", status_code=201, summary="Register a new clinic + its admin login")
def signup(data: SignupIn, db: Session = Depends(get_db)):
    if data.website:
        raise ValidationError("Sign-up failed.")
    if db.query(User.id).filter(func.lower(User.email) == data.email.lower()).first():
        raise BusinessRuleError(code="EMAIL_TAKEN", message="An account with this email already exists. Please sign in.")
    clinic = Clinic(name=data.clinic_name.strip(), slug=_unique_slug(db, data.clinic_name),
                    city=data.city.strip(), phone=data.phone)
    db.add(clinic)
    db.flush()
    user = User(email=data.email.lower(), password_hash=hash_password(data.password), role="clinic_admin",
                clinic_id=clinic.id, is_active=True)
    db.add(user)
    db.commit()
    token = create_access_token({"user_id": user.id, "role": user.role, "email": user.email})
    return {"access_token": token, "token_type": "bearer", "slug": clinic.slug}


@public_router.get("/{slug}", summary="Public clinic profile (for /c/<slug>)")
def public_clinic(slug: str, db: Session = Depends(get_db)):
    c = db.query(Clinic).filter(Clinic.slug == slug, Clinic.is_active == True).first()  # noqa: E712
    if c is None:
        raise NotFoundError("Clinic", slug)
    return {"name": c.name, "slug": c.slug, "city": c.city, "address": c.address, "phone": c.phone}


@public_router.get("", summary="[Platform admin] All clinics with usage")
def all_clinics(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    counts = dict(db.query(Doctor.clinic_id, func.count(Doctor.id)).filter(Doctor.status == "active")
                  .group_by(Doctor.clinic_id).all())
    return [{"id": c.id, "name": c.name, "slug": c.slug, "city": c.city, "is_pro": c.is_pro,
             "doctors": counts.get(c.id, 0), "created_at": c.created_at.isoformat()}
            for c in db.query(Clinic).order_by(Clinic.created_at.desc()).all()]


# ── clinic admin: profile ────────────────────────────────────

class ClinicUpdate(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    city: str = Field(..., min_length=2, max_length=60)
    address: str = Field("", max_length=250)
    phone: str

    _phone = field_validator("phone")(lambda v: _clean_phone(v))


@router.get("/me", summary="My clinic, plan and limits")
def me(db: Session = Depends(get_db), user: User = Depends(require_clinic_admin)):
    return _clinic_out(_clinic(db, user), db)


@router.put("/me", summary="Update clinic details")
def update_me(data: ClinicUpdate, db: Session = Depends(get_db), user: User = Depends(require_clinic_admin)):
    c = _clinic(db, user)
    c.name, c.city, c.address, c.phone = data.name.strip(), data.city.strip(), data.address.strip(), data.phone
    db.commit()
    return _clinic_out(c, db)


# ── clinic admin: doctors ────────────────────────────────────

class NewDoctor(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    specialization: VALID_SPECIALIZATIONS
    contact_number: str
    working_start_time: str = Field("09:00", pattern=r"^\d{2}:\d{2}$")
    working_end_time: str = Field("17:00", pattern=r"^\d{2}:\d{2}$")
    working_days: list[str] = Field(default=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"], min_length=1)
    consultation_fee: int | None = Field(None, ge=0, le=100000)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)

    _phone = field_validator("contact_number")(lambda v: _clean_phone(v))

    @field_validator("working_days")
    @classmethod
    def _days(cls, v: list[str]) -> list[str]:
        bad = [d for d in v if d not in VALID_DAYS]
        if bad:
            raise ValueError(f"Unknown day(s): {', '.join(bad)}")
        return v


def _doctor_out(d: Doctor, login: User | None, fee: int | None) -> dict:
    return {"id": d.id, "full_name": d.full_name, "specialization": d.specialization,
            "contact_number": d.contact_number, "working_start_time": d.working_start_time,
            "working_end_time": d.working_end_time, "working_days": d.working_days_list,
            "status": d.status, "email": login.email if login else None, "consultation_fee": fee}


@router.get("/doctors", summary="Doctors in my clinic")
def my_doctors(db: Session = Depends(get_db), user: User = Depends(require_clinic_admin)):
    docs = db.query(Doctor).filter(Doctor.clinic_id == user.clinic_id).order_by(Doctor.status, Doctor.full_name).all()
    ids = [d.id for d in docs] or [0]
    logins = {u.doctor_id: u for u in db.query(User).filter(User.doctor_id.in_(ids))}
    fees = dict(db.query(DoctorProfile.doctor_id, DoctorProfile.consultation_fee).filter(DoctorProfile.doctor_id.in_(ids)))
    return [_doctor_out(d, logins.get(d.id), fees.get(d.id)) for d in docs]


@router.post("/doctors", status_code=201, summary="Add a doctor (and their login) to my clinic")
def add_doctor(data: NewDoctor, db: Session = Depends(get_db), user: User = Depends(require_clinic_admin)):
    c = _clinic(db, user)
    active = db.query(Doctor).filter(Doctor.clinic_id == c.id, Doctor.status == "active").count()
    if c.doctor_limit is not None and active >= c.doctor_limit:
        raise BusinessRuleError(code="PLAN_LIMIT",
                                message=f"Free plan allows {c.doctor_limit} doctors. Upgrade to Pro for unlimited doctors.")
    if time_from_str(data.working_end_time) <= time_from_str(data.working_start_time):
        raise BusinessRuleError(code="INVALID_WORKING_HOURS", message="End time must be after start time.")
    if db.query(User.id).filter(func.lower(User.email) == data.email.lower()).first():
        raise BusinessRuleError(code="EMAIL_TAKEN", message="This email already has an account.")
    d = Doctor(full_name=data.full_name.strip(), specialization=data.specialization, contact_number=data.contact_number,
               working_start_time=data.working_start_time, working_end_time=data.working_end_time,
               working_days=",".join(data.working_days), status="active", clinic_id=c.id)
    db.add(d)
    db.flush()
    login = User(email=data.email.lower(), password_hash=hash_password(data.password), role="doctor",
                 doctor_id=d.id, is_active=True)
    db.add(login)
    if data.consultation_fee is not None:
        db.add(DoctorProfile(doctor_id=d.id, consultation_fee=data.consultation_fee))
    db.commit()
    return _doctor_out(d, login, data.consultation_fee)


@router.patch("/doctors/{doctor_id}/{action}", summary="Activate / deactivate a doctor in my clinic")
def set_doctor_status(doctor_id: int, action: str, db: Session = Depends(get_db),
                      user: User = Depends(require_clinic_admin)):
    if action not in ("activate", "deactivate"):
        raise NotFoundError("Action", action)
    d = _my_doctor(db, user, doctor_id)
    if action == "activate" and d.status != "active":
        c = _clinic(db, user)
        active = db.query(Doctor).filter(Doctor.clinic_id == c.id, Doctor.status == "active").count()
        if c.doctor_limit is not None and active >= c.doctor_limit:
            raise BusinessRuleError(code="PLAN_LIMIT", message="Upgrade to Pro to have more active doctors.")
    d.status = "active" if action == "activate" else "inactive"
    db.query(User).filter(User.doctor_id == d.id).update({"is_active": action == "activate"})  # login follows
    db.commit()
    return {"id": d.id, "status": d.status}


# ── clinic admin: appointments + stats ───────────────────────

@router.get("/appointments", summary="Appointments at my clinic")
def my_appointments(
    when: str = Query("upcoming", pattern="^(today|upcoming|past)$"),
    db: Session = Depends(get_db), user: User = Depends(require_clinic_admin),
):
    q = db.query(Appointment).join(Doctor, Doctor.id == Appointment.doctor_id).filter(Doctor.clinic_id == user.clinic_id)
    today = date.today()
    if when == "today":
        q = q.filter(Appointment.appointment_date == today).order_by(Appointment.start_time)
    elif when == "upcoming":
        q = q.filter(Appointment.appointment_date >= today, Appointment.status == "scheduled") \
             .order_by(Appointment.appointment_date, Appointment.start_time)
    else:
        q = q.filter(Appointment.appointment_date < today).order_by(Appointment.appointment_date.desc(), Appointment.start_time.desc())
    rows = q.limit(200).all()
    paid = {p for (p,) in db.query(Payment.appointment_id).filter(
        Payment.appointment_id.in_([a.id for a in rows] or [0]), Payment.status == "paid")}
    return [{
        "id": a.id, "date": a.appointment_date.isoformat(), "start_time": a.start_time, "end_time": a.end_time,
        "status": a.status, "reason": a.reason, "paid_online": a.id in paid,
        "patient_name": a.patient.full_name if a.patient else "", "patient_phone": a.patient.contact_number if a.patient else "",
        "doctor_name": a.doctor.full_name if a.doctor else "", "doctor_id": a.doctor_id,
    } for a in rows]


@router.post("/appointments/{appointment_id}/cancel", summary="Cancel an appointment at my clinic")
def cancel_appointment(appointment_id: int, db: Session = Depends(get_db), user: User = Depends(require_clinic_admin)):
    a = _my_appt(db, user, appointment_id)
    ok, msg = validate_status_transition(a.status, "cancelled")
    if not ok:
        raise BusinessRuleError(code="INVALID_STATUS_TRANSITION", message=msg)
    a.status, a.updated_at = "cancelled", datetime.utcnow()
    db.commit()
    notify_appointment(db, a, "Cancelled by clinic", user)
    return {"id": a.id, "status": a.status}


@router.get("/stats", summary="Headline numbers for my clinic")
def stats(db: Session = Depends(get_db), user: User = Depends(require_clinic_admin)):
    base = db.query(Appointment).join(Doctor, Doctor.id == Appointment.doctor_id).filter(Doctor.clinic_id == user.clinic_id)
    today, month_start = date.today(), date.today().replace(day=1)
    revenue = db.query(func.coalesce(func.sum(Payment.amount_paise), 0)) \
        .join(Appointment, Appointment.id == Payment.appointment_id).join(Doctor, Doctor.id == Appointment.doctor_id) \
        .filter(Doctor.clinic_id == user.clinic_id, Payment.status == "paid", Appointment.appointment_date >= month_start).scalar()
    return {
        "doctors": db.query(Doctor).filter(Doctor.clinic_id == user.clinic_id, Doctor.status == "active").count(),
        "today": base.filter(Appointment.appointment_date == today, Appointment.status != "cancelled").count(),
        "upcoming": base.filter(Appointment.appointment_date >= today, Appointment.status == "scheduled").count(),
        "completed_this_month": base.filter(Appointment.appointment_date >= month_start, Appointment.status == "completed").count(),
        "patients_this_month": base.filter(Appointment.appointment_date >= month_start)
                                   .with_entities(func.count(func.distinct(Appointment.patient_id))).scalar(),
        "online_revenue_this_month": int(revenue) // 100,
    }


# ── clinic admin: Pro plan (Razorpay one-time payment per 30 days) ──

class VerifyIn(BaseModel):
    razorpay_order_id: str = Field(..., max_length=64)
    razorpay_payment_id: str = Field(..., max_length=64)
    razorpay_signature: str = Field(..., max_length=128)


@router.post("/upgrade/order", summary="Start paying for 30 days of Pro")
def upgrade_order(db: Session = Depends(get_db), user: User = Depends(require_clinic_admin)):
    if not settings.payments_enabled:
        raise BusinessRuleError(code="PAYMENTS_OFF", message="Online payment isn't set up yet.")
    c = _clinic(db, user)
    amount = PRO_PRICE_RUPEES * 100
    order_id = create_razorpay_order(amount, f"clinic_{c.id}_{int(datetime.utcnow().timestamp())}")
    db.add(ClinicPayment(clinic_id=c.id, order_id=order_id, amount_paise=amount))
    db.commit()
    return {"key_id": settings.RAZORPAY_KEY_ID, "order_id": order_id, "amount": amount, "currency": "INR",
            "name": "MediCare for Clinics", "description": f"Pro plan · {PRO_DAYS} days · {c.name}",
            "prefill": {"email": user.email, "contact": c.phone}}


@router.post("/upgrade/verify", summary="Confirm Pro payment (signature checked on the server)")
def upgrade_verify(data: VerifyIn, db: Session = Depends(get_db), user: User = Depends(require_clinic_admin)):
    if not settings.payments_enabled:
        raise BusinessRuleError(code="PAYMENTS_OFF", message="Online payment isn't set up yet.")
    pay = db.query(ClinicPayment).filter(ClinicPayment.order_id == data.razorpay_order_id,
                                         ClinicPayment.clinic_id == user.clinic_id).first()
    if pay is None:
        raise BusinessRuleError(code="UNKNOWN_ORDER", message="Payment not recognised.")
    c = _clinic(db, user)
    if pay.status == "paid":
        return _clinic_out(c, db)
    expected = hmac.new(settings.RAZORPAY_KEY_SECRET.encode(),
                        f"{data.razorpay_order_id}|{data.razorpay_payment_id}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, data.razorpay_signature):
        raise BusinessRuleError(code="BAD_SIGNATURE", message="Payment could not be verified.")
    now = datetime.utcnow()
    pay.status, pay.payment_id, pay.paid_at = "paid", data.razorpay_payment_id, now
    c.pro_until = max(c.pro_until or now, now) + timedelta(days=PRO_DAYS)  # renewing early stacks the days
    db.commit()
    return _clinic_out(c, db)