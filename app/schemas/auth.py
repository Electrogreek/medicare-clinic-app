"""Authentication-related Pydantic schemas."""
from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeResponse(BaseModel):
    user_id: int
    email: str
    role: str
    patient_id: int | None = None
    doctor_id: int | None = None
    is_active: bool
