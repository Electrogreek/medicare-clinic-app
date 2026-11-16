"""Doctor Pydantic schemas."""
import re
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

VALID_SPECIALIZATIONS = Literal[
    "Cardiology", "Paediatrics", "General Medicine", "Dermatology", "Orthopedics"
]
VALID_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
CONTACT_PATTERN = re.compile(r"^\+?\d{10,15}$")
TIME_PATTERN = re.compile(r"^\d{2}:\d{2}$")


class DoctorBase(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    specialization: VALID_SPECIALIZATIONS
    contact_number: str
    working_start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    working_end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    working_days: list[str] = Field(
        default=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    )

    @field_validator("contact_number")
    @classmethod
    def validate_contact(cls, v: str) -> str:
        if not CONTACT_PATTERN.match(v):
            raise ValueError("contact_number must be 10–15 digits, optionally prefixed with '+'.")
        return v

    @field_validator("working_days")
    @classmethod
    def validate_working_days(cls, v: list[str]) -> list[str]:
        for day in v:
            if day not in VALID_DAYS:
                raise ValueError(f"Invalid working day: '{day}'. Must be one of {VALID_DAYS}.")
        if not v:
            raise ValueError("working_days must not be empty.")
        return v

    @field_validator("working_end_time")
    @classmethod
    def validate_time_format(cls, v: str) -> str:
        try:
            h, m = map(int, v.split(":"))
            if not (0 <= h <= 23 and 0 <= m <= 59):
                raise ValueError
        except (ValueError, AttributeError):
            raise ValueError("Time must be in HH:MM format.")
        return v

    def model_post_init(self, __context) -> None:
        # Validate end > start
        from app.core.business_rules import time_from_str
        try:
            start = time_from_str(self.working_start_time)
            end = time_from_str(self.working_end_time)
            if end <= start:
                raise ValueError("working_end_time must be after working_start_time.")
        except Exception as e:
            if "must be after" in str(e):
                raise


class DoctorCreate(DoctorBase):
    pass


class DoctorUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=100)
    specialization: Optional[VALID_SPECIALIZATIONS] = None
    contact_number: Optional[str] = None
    working_start_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    working_end_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    working_days: Optional[list[str]] = None

    @field_validator("contact_number")
    @classmethod
    def validate_contact(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not CONTACT_PATTERN.match(v):
            raise ValueError("contact_number must be 10–15 digits, optionally prefixed with '+'.")
        return v

    @field_validator("working_days")
    @classmethod
    def validate_working_days(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        for day in v:
            if day not in VALID_DAYS:
                raise ValueError(f"Invalid working day: '{day}'. Must be one of {VALID_DAYS}.")
        if not v:
            raise ValueError("working_days must not be empty.")
        return v


class DoctorResponse(BaseModel):
    id: int
    full_name: str
    specialization: str
    contact_number: str
    working_start_time: str
    working_end_time: str
    working_days: list[str]
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("working_days", mode="before")
    @classmethod
    def parse_working_days(cls, v):
        if isinstance(v, str):
            return [d.strip() for d in v.split(",") if d.strip()]
        return v
