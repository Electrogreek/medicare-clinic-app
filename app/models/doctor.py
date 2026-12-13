"""Doctor model."""
from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    specialization: Mapped[str] = mapped_column(
        Enum(
            "Cardiology",
            "Paediatrics",
            "General Medicine",
            "Dermatology",
            "Orthopedics",
            name="specialization_enum",
        ),
        nullable=False,
    )
    contact_number: Mapped[str] = mapped_column(String(20), nullable=False)
    # Stored as "HH:MM" strings for SQLite compatibility
    working_start_time: Mapped[str] = mapped_column(String(5), nullable=False, default="09:00")
    working_end_time: Mapped[str] = mapped_column(String(5), nullable=False, default="17:00")
    # Stored as comma-separated days e.g. "Monday,Tuesday,Wednesday,Thursday,Friday"
    working_days: Mapped[str] = mapped_column(
        String(100), nullable=False, default="Monday,Tuesday,Wednesday,Thursday,Friday"
    )
    status: Mapped[str] = mapped_column(
        Enum("active", "inactive", name="doctor_status"), default="active", nullable=False
    )
    # Which clinic this doctor works at (multi-clinic). Filled for old rows on startup.
    clinic_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("clinics.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    appointments: Mapped[list["Appointment"]] = relationship(  # type: ignore[name-defined]
        "Appointment", back_populates="doctor"
    )
    clinic: Mapped[Optional["Clinic"]] = relationship("Clinic", lazy="joined")  # type: ignore[name-defined]

    @property
    def working_days_list(self) -> list[str]:
        """Return working days as a list."""
        return [d.strip() for d in self.working_days.split(",") if d.strip()]

    def __repr__(self) -> str:
        return f"<Doctor id={self.id} name={self.full_name}>"