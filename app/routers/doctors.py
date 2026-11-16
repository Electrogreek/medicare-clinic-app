"""Doctors router."""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user, require_admin
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.doctor import DoctorCreate, DoctorResponse, DoctorUpdate
from app.services import doctor_service

router = APIRouter(prefix="/api/v1/doctors", tags=["Doctors"])


@router.post("", response_model=DoctorResponse, status_code=status.HTTP_201_CREATED,
             summary="[Admin] Create a doctor")
def create_doctor(data: DoctorCreate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return doctor_service.create_doctor(db, data)


@router.get("", response_model=PaginatedResponse[DoctorResponse],
            summary="List doctors (all authenticated roles)")
def list_doctors(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    name: str | None = Query(None),
    specialization: str | None = Query(None),
    status: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return doctor_service.list_doctors(db, page, page_size, name, specialization, status)


@router.get("/{doctor_id}", response_model=DoctorResponse, summary="Get doctor by ID")
def get_doctor(doctor_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return doctor_service.get_doctor_or_404(db, doctor_id)


@router.put("/{doctor_id}", response_model=DoctorResponse, summary="[Admin] Update a doctor")
def update_doctor(doctor_id: int, data: DoctorUpdate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return doctor_service.update_doctor(db, doctor_id, data)


@router.patch("/{doctor_id}/deactivate", response_model=DoctorResponse,
              summary="[Admin] Deactivate a doctor")
def deactivate_doctor(doctor_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return doctor_service.deactivate_doctor(db, doctor_id)



@router.post(
    "",
    response_model=DoctorResponse,
    status_code=status.HTTP_201_CREATED,
    summary="[Admin] Create a doctor",
)
def create_doctor(
    data: DoctorCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return doctor_service.create_doctor(db, data)


@router.get(
    "",
    response_model=PaginatedResponse[DoctorResponse],
    summary="List doctors (Admin + Patient)",
    description="Both roles can list and filter doctors.",
)
def list_doctors(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    name: str | None = Query(None),
    specialization: str | None = Query(None),
    status: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return doctor_service.list_doctors(db, page, page_size, name, specialization, status)


@router.get(
    "/{doctor_id}",
    response_model=DoctorResponse,
    summary="Get doctor by ID (Admin + Patient)",
)
def get_doctor(
    doctor_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return doctor_service.get_doctor_or_404(db, doctor_id)


@router.put(
    "/{doctor_id}",
    response_model=DoctorResponse,
    summary="[Admin] Update a doctor",
)
def update_doctor(
    doctor_id: int,
    data: DoctorUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return doctor_service.update_doctor(db, doctor_id, data)


@router.patch(
    "/{doctor_id}/deactivate",
    response_model=DoctorResponse,
    summary="[Admin] Deactivate a doctor",
    description="Sets doctor status to inactive. Historical appointments are preserved.",
)
def deactivate_doctor(
    doctor_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return doctor_service.deactivate_doctor(db, doctor_id)
