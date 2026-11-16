"""Extended profiles — extra details beyond the signup form (separate tables: no migration needed)."""
from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class DoctorProfile(Base):
    __tablename__ = "doctor_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    doctor_id: Mapped[int] = mapped_column(Integer, ForeignKey("doctors.id"), nullable=False, unique=True, index=True)
    bio: Mapped[str] = mapped_column(Text, nullable=False, default="")
    qualifications: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    experience_years: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    languages: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    consultation_fee: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class PatientProfile(Base):
    __tablename__ = "patient_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    patient_id: Mapped[int] = mapped_column(Integer, ForeignKey("patients.id"), nullable=False, unique=True, index=True)
    blood_group: Mapped[str] = mapped_column(String(3), nullable=False, default="")
    height_cm: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    emergency_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    emergency_phone: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    address: Mapped[str] = mapped_column(String(250), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)