"""Online consultation fee via Razorpay (UPI / cards / netbanking). Pay-at-clinic still works when off.

Flow: patient → POST /order → Razorpay Checkout popup → POST /verify (signature checked on server) → paid.
"""
import hashlib
import hmac
from datetime import datetime

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import AppError, BusinessRuleError, ForbiddenError
from app.db import get_db
from app.dependencies import get_current_user
from app.models.appointment import Appointment
from app.models.engagement import Payment
from app.models.profile import DoctorProfile
from app.models.user import User
from app.services.appointment_service import get_appointment_for_user
from app.services.notify import notify_appointment

router = APIRouter(prefix="/api/v1/payments", tags=["Payments"])
RAZORPAY_ORDERS = "https://api.razorpay.com/v1/orders"


class OrderIn(BaseModel):
    appointment_id: int


class VerifyIn(BaseModel):
    razorpay_order_id: str = Field(..., max_length=64)
    razorpay_payment_id: str = Field(..., max_length=64)
    razorpay_signature: str = Field(..., max_length=128)


def _patient(user: User) -> None:
    if user.role != "patient":
        raise ForbiddenError("Online payment is for patient accounts.")


def _enabled() -> None:
    if not settings.payments_enabled:
        raise BusinessRuleError(code="PAYMENTS_OFF", message="Online payment isn't available — please pay at the clinic.")


def create_razorpay_order(amount_paise: int, receipt: str) -> str:
    """Returns Razorpay order id. Separate function so tests can replace it."""
    try:
        r = httpx.post(RAZORPAY_ORDERS, auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET),
                       json={"amount": amount_paise, "currency": "INR", "receipt": receipt}, timeout=15)
        r.raise_for_status()
        return r.json()["id"]
    except (httpx.HTTPError, KeyError):
        raise AppError(502, "PAYMENT_GATEWAY", "Payment service is busy. Please try again in a minute.")


def _is_paid(db: Session, appointment_id: int) -> bool:
    return db.query(Payment).filter(Payment.appointment_id == appointment_id, Payment.status == "paid").first() is not None


@router.get("/mine", summary="[Patient] Is online payment on + which of my appointments are paid")
def mine(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _patient(current_user)
    paid = db.query(Payment.appointment_id).join(Appointment, Appointment.id == Payment.appointment_id).filter(
        Appointment.patient_id == current_user.patient_id, Payment.status == "paid"
    ).all()
    return {"enabled": settings.payments_enabled, "paid": [a for (a,) in paid]}


@router.post("/order", summary="[Patient] Start paying the consultation fee for an appointment")
def create_order(data: OrderIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _patient(current_user)
    _enabled()
    appt = get_appointment_for_user(db, data.appointment_id, current_user)  # ownership enforced
    if appt.status != "scheduled":
        raise BusinessRuleError(code="NOT_PAYABLE", message=f"This appointment is {appt.status}.")
    if _is_paid(db, appt.id):
        raise BusinessRuleError(code="ALREADY_PAID", message="This appointment is already paid.")
    prof = db.query(DoctorProfile).filter(DoctorProfile.doctor_id == appt.doctor_id).first()
    if not prof or not prof.consultation_fee:
        raise BusinessRuleError(code="NO_FEE", message="This doctor's fee is collected at the clinic.")

    amount = prof.consultation_fee * 100  # ₹ → paise; price always from the server, never the browser
    order_id = create_razorpay_order(amount, f"appt_{appt.id}")
    db.add(Payment(appointment_id=appt.id, order_id=order_id, amount_paise=amount))
    db.commit()
    p = appt.patient
    return {
        "key_id": settings.RAZORPAY_KEY_ID, "order_id": order_id, "amount": amount, "currency": "INR",
        "name": "MediCare Clinic",
        "description": f"Consultation · {appt.doctor.full_name} · {appt.appointment_date:%d %b} {appt.start_time}",
        "prefill": {"name": p.full_name, "email": p.email, "contact": p.contact_number} if p else {},
    }


@router.post("/verify", summary="[Patient] Confirm payment (Razorpay signature checked on the server)")
def verify(data: VerifyIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _patient(current_user)
    _enabled()
    pay = db.query(Payment).filter(Payment.order_id == data.razorpay_order_id).first()
    if pay is None:
        raise BusinessRuleError(code="UNKNOWN_ORDER", message="Payment not recognised.")
    appt = get_appointment_for_user(db, pay.appointment_id, current_user)
    if pay.status == "paid":
        return {"ok": True, "appointment_id": appt.id}

    expected = hmac.new(settings.RAZORPAY_KEY_SECRET.encode(),
                        f"{data.razorpay_order_id}|{data.razorpay_payment_id}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, data.razorpay_signature):
        raise BusinessRuleError(code="BAD_SIGNATURE", message="Payment could not be verified. If money was deducted, it will be refunded automatically.")

    pay.status, pay.payment_id, pay.paid_at = "paid", data.razorpay_payment_id, datetime.utcnow()
    db.commit()
    notify_appointment(db, appt, f"Paid ₹{pay.amount_paise // 100} online", current_user)
    return {"ok": True, "appointment_id": appt.id}