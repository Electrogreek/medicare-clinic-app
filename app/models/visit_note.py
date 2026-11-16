"""Visit note model — doctor's diagnosis, prescription and notes per appointment."""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class VisitNote(Base):
    __tablename__ = "visit_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # One note per appointment
    appointment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("appointments.id"), nullable=False, unique=True, index=True
    )
    diagnosis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    prescription: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )