"""Doctor service — CRUD operations."""
import math
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, BusinessRuleError
from app.models.doctor import Doctor
from app.schemas.common import PaginatedResponse
from app.schemas.doctor import DoctorCreate, DoctorResponse, DoctorUpdate


def _days_list_to_str(days: list[str]) -> str:
    return ",".join(days)


def create_doctor(db: Session, data: DoctorCreate) -> Doctor:
    """Create a new doctor record."""
    from app.core.business_rules import time_from_str
    start = time_from_str(data.working_start_time)
    end = time_from_str(data.working_end_time)
    if end <= start:
        raise BusinessRuleError(
            code="INVALID_WORKING_HOURS",
            message="working_end_time must be strictly after working_start_time.",
        )

    doctor = Doctor(
        full_name=data.full_name,
        specialization=data.specialization,
        contact_number=data.contact_number,
        working_start_time=data.working_start_time,
        working_end_time=data.working_end_time,
        working_days=_days_list_to_str(data.working_days),
        status="active",
    )
    db.add(doctor)
    db.commit()
    db.refresh(doctor)
    return doctor


def get_doctor_or_404(db: Session, doctor_id: int) -> Doctor:
    """Fetch a doctor by ID or raise 404."""
    doctor = db.query(Doctor).filter(Doctor.id == doctor_id).first()
    if not doctor:
        raise NotFoundError("Doctor", doctor_id)
    return doctor


def list_doctors(
    db: Session,
    page: int = 1,
    page_size: int = 10,
    name: str | None = None,
    specialization: str | None = None,
    status: str | None = None,
) -> PaginatedResponse[DoctorResponse]:
    """List doctors with optional filters and pagination."""
    page_size = min(page_size, 100)
    query = db.query(Doctor)

    if name:
        query = query.filter(Doctor.full_name.ilike(f"%{name}%"))
    if specialization:
        query = query.filter(Doctor.specialization == specialization)
    if status:
        query = query.filter(Doctor.status == status)

    total = query.count()
    doctors = query.offset((page - 1) * page_size).limit(page_size).all()

    return PaginatedResponse(
        items=[DoctorResponse.model_validate(d) for d in doctors],
        page=page,
        page_size=page_size,
        total=total,
        pages=math.ceil(total / page_size) if total > 0 else 0,
    )


def update_doctor(db: Session, doctor_id: int, data: DoctorUpdate) -> Doctor:
    """Update a doctor record."""
    doctor = get_doctor_or_404(db, doctor_id)
    update_data = data.model_dump(exclude_unset=True)

    # Validate working hours if either time is updated
    new_start = update_data.get("working_start_time", doctor.working_start_time)
    new_end = update_data.get("working_end_time", doctor.working_end_time)

    from app.core.business_rules import time_from_str
    if time_from_str(new_end) <= time_from_str(new_start):
        raise BusinessRuleError(
            code="INVALID_WORKING_HOURS",
            message="working_end_time must be strictly after working_start_time.",
        )

    for field, value in update_data.items():
        if field == "working_days" and isinstance(value, list):
            setattr(doctor, field, _days_list_to_str(value))
        else:
            setattr(doctor, field, value)

    doctor.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(doctor)
    return doctor


def deactivate_doctor(db: Session, doctor_id: int) -> Doctor:
    """
    Deactivate a doctor. Historical appointments are NOT modified —
    only new bookings will be prevented.
    """
    doctor = get_doctor_or_404(db, doctor_id)
    doctor.status = "inactive"
    doctor.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(doctor)
    return doctor
