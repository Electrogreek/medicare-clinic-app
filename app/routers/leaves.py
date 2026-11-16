"""Doctor leave days — blocked dates for booking."""
from datetime import date
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.db import get_db
from app.dependencies import get_current_user
from app.models.appointment import Appointment
from app.models.leave import DoctorLeave
from app.models.user import User

router = APIRouter(prefix="/api/v1/leaves", tags=["Doctor Leave"])


class LeaveIn(BaseModel):
    leave_date: date
    reason: str = Field("", max_length=120)

    @field_validator("leave_date")
    @classmethod
    def not_past(cls, v: date) -> date:
        if v < date.today():
            raise ValueError("Leave date can't be in the past.")
        return v


def _doctor(user: User) -> int:
    if user.role != "doctor":
        raise ForbiddenError("Only doctors manage leave days.")
    return user.doctor_id


@router.get("/mine", summary="[Doctor] Upcoming leave days")
def my_leaves(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    did = _doctor(current_user)
    rows = (db.query(DoctorLeave).filter(DoctorLeave.doctor_id == did, DoctorLeave.leave_date >= date.today())
            .order_by(DoctorLeave.leave_date).all())
    return [{"id": r.id, "leave_date": r.leave_date.isoformat(), "reason": r.reason} for r in rows]


@router.post("", status_code=201, summary="[Doctor] Block a date")
def add_leave(data: LeaveIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    did = _doctor(current_user)
    if db.query(DoctorLeave).filter(DoctorLeave.doctor_id == did, DoctorLeave.leave_date == data.leave_date).first():
        raise ConflictError(code="LEAVE_EXISTS", message="That date is already blocked.")
    booked = db.query(Appointment).filter(
        Appointment.doctor_id == did, Appointment.appointment_date == data.leave_date,
        Appointment.status == "scheduled",
    ).count()
    leave = DoctorLeave(doctor_id=did, leave_date=data.leave_date, reason=data.reason.strip())
    db.add(leave)
    db.commit()
    # Existing bookings are kept — doctor is told so they can reschedule them
    return {"id": leave.id, "leave_date": leave.leave_date.isoformat(), "reason": leave.reason,
            "existing_appointments": booked}


@router.delete("/{leave_id}", summary="[Doctor] Remove a blocked date")
def delete_leave(leave_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    did = _doctor(current_user)
    leave = db.query(DoctorLeave).filter(DoctorLeave.id == leave_id, DoctorLeave.doctor_id == did).first()
    if not leave:
        raise NotFoundError("Leave day", leave_id)
    db.delete(leave)
    db.commit()
    return {"ok": True}