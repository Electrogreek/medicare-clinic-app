"""User model for authentication."""
from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        Enum("admin", "patient", "doctor", "clinic_admin", name="user_role"), nullable=False
    )
    # For patient users — FK to patients table
    patient_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("patients.id"), nullable=True
    )
    # For doctor users — FK to doctors table
    doctor_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("doctors.id"), nullable=True
    )
    # For clinic_admin users — the one clinic they manage (platform admins have none)
    clinic_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("clinics.id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email} role={self.role}>"