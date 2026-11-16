"""Patient Pydantic schemas."""
import re
from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


VALID_GENDERS = Literal["male", "female", "other"]
VALID_STATUSES = Literal["active", "inactive"]

CONTACT_PATTERN = re.compile(r"^\+?\d{10,15}$")
NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z\s\-]{1,99}$")


class PatientBase(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    date_of_birth: date
    gender: VALID_GENDERS
    contact_number: str
    email: EmailStr
    allergies: Optional[str] = Field(None, max_length=500)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        v = v.strip()
        if not re.match(r"^[A-Za-z][A-Za-z\s\-]{1,99}$", v):
            raise ValueError("full_name must contain only letters, spaces, and hyphens.")
        return v

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob(cls, v: date) -> date:
        today = date.today()
        if v >= today:
            raise ValueError("date_of_birth must be in the past.")
        age = (today - v).days // 365
        if age > 120:
            raise ValueError("Patient age cannot exceed 120 years.")
        return v

    @field_validator("contact_number")
    @classmethod
    def validate_contact(cls, v: str) -> str:
        if not CONTACT_PATTERN.match(v):
            raise ValueError(
                "contact_number must be 10–15 digits, optionally prefixed with '+'."
            )
        return v


class PatientCreate(PatientBase):
    """Schema for creating a new patient (includes password)."""
    password: str = Field(..., min_length=8)


class PatientUpdate(BaseModel):
    """Schema for updating patient fields. All fields optional."""
    full_name: Optional[str] = Field(None, min_length=2, max_length=100)
    contact_number: Optional[str] = None
    allergies: Optional[str] = Field(None, max_length=500)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not re.match(r"^[A-Za-z][A-Za-z\s\-]{1,99}$", v):
            raise ValueError("full_name must contain only letters, spaces, and hyphens.")
        return v

    @field_validator("contact_number")
    @classmethod
    def validate_contact(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not CONTACT_PATTERN.match(v):
            raise ValueError(
                "contact_number must be 10–15 digits, optionally prefixed with '+'."
            )
        return v


class PatientResponse(BaseModel):
    """Schema for patient responses — never includes password."""
    id: int
    full_name: str
    date_of_birth: date
    gender: str
    contact_number: str
    email: str
    allergies: Optional[str]
    registration_date: datetime
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
