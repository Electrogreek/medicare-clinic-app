"""Patients router."""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user, require_admin, require_patient_ownership
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.patient import PatientCreate, PatientResponse, PatientUpdate
from app.services import patient_service

router = APIRouter(prefix="/api/v1/patients", tags=["Patients"])


@router.post(
    "",
    response_model=PatientResponse,
    status_code=status.HTTP_201_CREATED,
    summary="[Admin] Create a patient",
    description="Admin registers a patient on their behalf (walk-in). Creates login credentials.",
)
def create_patient(
    data: PatientCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return patient_service.create_patient_by_admin(db, data)


@router.get(
    "",
    response_model=PaginatedResponse[PatientResponse],
    summary="[Admin] List all patients",
    description="Returns a paginated, filterable list of all patients.",
)
def list_patients(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    name: str | None = Query(None),
    email: str | None = Query(None),
    contact: str | None = Query(None),
    status: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return patient_service.list_patients(db, page, page_size, name, email, contact, status)


@router.get(
    "/{patient_id}",
    response_model=PatientResponse,
    summary="Get patient by ID",
    description="Admin can view any patient. Patient can only view their own profile.",
)
def get_patient(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Ownership check (admin bypasses automatically)
    require_patient_ownership(patient_id, current_user)
    return patient_service.get_patient_or_404(db, patient_id)


@router.put(
    "/{patient_id}",
    response_model=PatientResponse,
    summary="Update patient profile",
    description="Admin can update any patient. Patient can only update their own allowed fields.",
)
def update_patient(
    patient_id: int,
    data: PatientUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_patient_ownership(patient_id, current_user)
    return patient_service.update_patient(db, patient_id, data)


@router.patch(
    "/{patient_id}/deactivate",
    response_model=PatientResponse,
    summary="[Admin] Deactivate a patient",
    description="Sets the patient status to inactive. Linked user account is also deactivated.",
)
def deactivate_patient(
    patient_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return patient_service.deactivate_patient(db, patient_id)
