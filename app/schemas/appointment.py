"""Appointment Pydantic schemas."""
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class AppointmentCreate(BaseModel):
    patient_id: int
    doctor_id: int
    appointment_date: date
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    reason: str = Field(..., min_length=5, max_length=300)

    @field_validator("start_time")
    @classmethod
    def validate_start_time(cls, v: str) -> str:
        from app.core.business_rules import validate_slot_alignment
        if not validate_slot_alignment(v):
            raise ValueError(
                "start_time must be on a 30-minute boundary (e.g., 09:00, 09:30, 10:00)."
            )
        return v

    @field_validator("appointment_date")
    @classmethod
    def validate_date_not_past(cls, v: date) -> date:
        if v < date.today():
            raise ValueError("appointment_date must not be in the past.")
        return v


class AppointmentReschedule(BaseModel):
    appointment_date: date
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    reason: Optional[str] = Field(None, min_length=5, max_length=300)

    @field_validator("start_time")
    @classmethod
    def validate_start_time(cls, v: str) -> str:
        from app.core.business_rules import validate_slot_alignment
        if not validate_slot_alignment(v):
            raise ValueError(
                "start_time must be on a 30-minute boundary (e.g., 09:00, 09:30, 10:00)."
            )
        return v

    @field_validator("appointment_date")
    @classmethod
    def validate_date_not_past(cls, v: date) -> date:
        if v < date.today():
            raise ValueError("appointment_date must not be in the past.")
        return v


class PatientSummary(BaseModel):
    id: int
    full_name: str
    email: str
    model_config = {"from_attributes": True}


class DoctorSummary(BaseModel):
    id: int
    full_name: str
    specialization: str
    model_config = {"from_attributes": True}


class AppointmentResponse(BaseModel):
    id: int
    patient_id: int
    doctor_id: int
    appointment_date: date
    start_time: str
    end_time: str
    reason: str
    status: str
    created_at: datetime
    updated_at: datetime
    patient: Optional[PatientSummary] = None
    doctor: Optional[DoctorSummary] = None

    model_config = {"from_attributes": True}
