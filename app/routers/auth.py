"""Authentication router — register, login, me."""
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.auth import LoginRequest, MeResponse, TokenResponse
from app.schemas.patient import PatientCreate, PatientResponse
from app.services import auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=PatientResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Patient self-registration",
    description="Register a new patient account. Creates both a Patient record and login credentials.",
)
def register(data: PatientCreate, db: Session = Depends(get_db)):
    patient, user = auth_service.register_patient(db, data)
    return patient


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login and get JWT token",
    description="Authenticate with email and password. Returns a Bearer JWT token.",
)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    return auth_service.login(db, data)


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Get current authenticated user",
    description="Returns the role and profile info of the authenticated user.",
)
def me(current_user: User = Depends(get_current_user)):
    return auth_service.get_me(current_user)
