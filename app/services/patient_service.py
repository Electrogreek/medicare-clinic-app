"""Patient service — CRUD operations with business rules."""
import math
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.patient import Patient
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.patient import PatientCreate, PatientResponse, PatientUpdate
from app.core.security import hash_password


def create_patient_by_admin(db: Session, data: PatientCreate) -> Patient:
    """Admin creates a patient without creating a User login account."""
    if db.query(Patient).filter(Patient.email == data.email).first():
        raise ConflictError(
            code="EMAIL_CONFLICT",
            message=f"A patient with email '{data.email}' already exists.",
        )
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

    # Also create a linked User account so patient can log in
    if db.query(User).filter(User.email == data.email).first() is None:
        user = User(
            email=data.email,
            password_hash=hash_password(data.password),
            role="patient",
            patient_id=None,  # Will be set after flush
            is_active=True,
        )
        db.add(patient)
        db.flush()
        user.patient_id = patient.id
        db.add(user)

    db.commit()
    db.refresh(patient)
    return patient


def get_patient_or_404(db: Session, patient_id: int) -> Patient:
    """Fetch a patient by ID or raise 404."""
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise NotFoundError("Patient", patient_id)
    return patient


def list_patients(
    db: Session,
    page: int = 1,
    page_size: int = 10,
    name: str | None = None,
    email: str | None = None,
    contact: str | None = None,
    status: str | None = None,
) -> PaginatedResponse[PatientResponse]:
    """List patients with optional filters and pagination."""
    page_size = min(page_size, 100)
    query = db.query(Patient)

    if name:
        query = query.filter(Patient.full_name.ilike(f"%{name}%"))
    if email:
        query = query.filter(Patient.email.ilike(f"%{email}%"))
    if contact:
        query = query.filter(Patient.contact_number.ilike(f"%{contact}%"))
    if status:
        query = query.filter(Patient.status == status)

    total = query.count()
    patients = query.offset((page - 1) * page_size).limit(page_size).all()

    return PaginatedResponse(
        items=[PatientResponse.model_validate(p) for p in patients],
        page=page,
        page_size=page_size,
        total=total,
        pages=math.ceil(total / page_size) if total > 0 else 0,
    )


def update_patient(db: Session, patient_id: int, data: PatientUpdate) -> Patient:
    """Update allowed patient fields."""
    patient = get_patient_or_404(db, patient_id)
    update_data = data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(patient, field, value)

    patient.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(patient)
    return patient


def deactivate_patient(db: Session, patient_id: int) -> Patient:
    """Set patient status to inactive. Also deactivates linked user account."""
    patient = get_patient_or_404(db, patient_id)
    patient.status = "inactive"
    patient.updated_at = datetime.utcnow()

    # Deactivate linked user account
    user = db.query(User).filter(User.patient_id == patient_id).first()
    if user:
        user.is_active = False

    db.commit()
    db.refresh(patient)
    return patient
