"""Clinics (tenants). Each doctor belongs to one clinic; patients are shared across all clinics."""
from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, event, select
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.doctor import Doctor

FREE_DOCTOR_LIMIT = 2          # Free plan: up to 2 doctors
PRO_PRICE_RUPEES = 999         # Pro plan: unlimited doctors, per 30 days
PRO_DAYS = 30


class Clinic(Base):
    __tablename__ = "clinics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)  # /c/<slug>
    city: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    address: Mapped[str] = mapped_column(String(250), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    pro_until: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    @property
    def is_pro(self) -> bool:
        return self.pro_until is not None and self.pro_until > datetime.utcnow()

    @property
    def doctor_limit(self) -> Optional[int]:
        return None if self.is_pro else FREE_DOCTOR_LIMIT


class ClinicPayment(Base):
    """Pro plan payments (Razorpay). One row per checkout attempt."""
    __tablename__ = "clinic_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    clinic_id: Mapped[int] = mapped_column(Integer, ForeignKey("clinics.id"), nullable=False, index=True)
    order_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    payment_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, unique=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="created")  # created | paid
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


@event.listens_for(Doctor, "before_insert")
def _doctor_default_clinic(mapper, connection, target: Doctor) -> None:
    """A doctor added without a clinic (platform admin, seed data) joins the first clinic."""
    if target.clinic_id is None:
        target.clinic_id = connection.execute(select(Clinic.id).order_by(Clinic.id).limit(1)).scalar()