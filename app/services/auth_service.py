"""Authentication service — registration, login, token generation."""
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.patient import Patient
from app.models.user import User
from app.schemas.auth import LoginRequest, MeResponse, TokenResponse
from app.schemas.patient import PatientCreate


def register_patient(db: Session, data: PatientCreate) -> tuple[Patient, User]:
    """Register a new patient with a linked User account."""
    # Check for duplicate email on Patient table
    if db.query(Patient).filter(Patient.email == data.email).first():
        raise ConflictError(
            code="EMAIL_CONFLICT",
            message=f"A patient with email '{data.email}' already exists.",
        )
    # Check for duplicate email on User table
    if db.query(User).filter(User.email == data.email).first():
        raise ConflictError(
            code="EMAIL_CONFLICT",
            message=f"An account with email '{data.email}' already exists.",
        )

    # Create Patient record
    patient = Patient(
        full_name=data.full_name,
        date_of_birth=data.date_of_birth,
        gender=data.gender,
        contact_number=data.contact_number,
        email=data.email,
        allergies=data.allergies,
        registration_date=datetime.utcnow(),
        status="active",
    )
    db.add(patient)
    db.flush()  # Get patient.id without committing

    # Create User record linked to patient
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        role="patient",
        patient_id=patient.id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(patient)
    db.refresh(user)
    return patient, user


def login(db: Session, data: LoginRequest) -> TokenResponse:
    """Authenticate a user and return a JWT token."""
    user = db.query(User).filter(User.email == data.email).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password.")
    if not user.is_active:
        raise UnauthorizedError("This account has been deactivated.")

    payload = {
        "user_id": user.id,
        "role": user.role,
        "email": user.email,
    }
    if user.role == "patient" and user.patient_id:
        payload["patient_id"] = user.patient_id
    if user.role == "doctor" and user.doctor_id:
        payload["doctor_id"] = user.doctor_id

    token = create_access_token(payload)
    return TokenResponse(access_token=token, token_type="bearer")


def get_me(user: User) -> MeResponse:
    """Return current user info from the User model."""
    return MeResponse(
        user_id=user.id,
        email=user.email,
        role=user.role,
        patient_id=user.patient_id,
        doctor_id=user.doctor_id,
        is_active=user.is_active,
    )
