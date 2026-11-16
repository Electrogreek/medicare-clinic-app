"""Reviews — patient rates a completed visit; doctor sees own reviews."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError, ConflictError, ForbiddenError
from app.db import get_db
from app.dependencies import get_current_user
from app.models.patient import Patient
from app.models.review import Review
from app.models.user import User
from app.services.appointment_service import get_appointment_for_user

router = APIRouter(prefix="/api/v1", tags=["Reviews"])


class ReviewIn(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field("", max_length=500)


@router.post("/appointments/{appointment_id}/review", status_code=201, summary="[Patient] Rate a completed visit")
def create_review(appointment_id: int, data: ReviewIn, db: Session = Depends(get_db),
                  current_user: User = Depends(get_current_user)):
    if current_user.role != "patient":
        raise ForbiddenError("Only patients can leave reviews.")
    appt = get_appointment_for_user(db, appointment_id, current_user)  # own appointment only
    if appt.status != "completed":
        raise BusinessRuleError(code="NOT_COMPLETED", message="You can only review a completed visit.")
    if db.query(Review).filter(Review.appointment_id == appt.id).first():
        raise ConflictError(code="ALREADY_REVIEWED", message="You've already reviewed this visit.")
    r = Review(appointment_id=appt.id, patient_id=appt.patient_id, doctor_id=appt.doctor_id,
               rating=data.rating, comment=data.comment.strip())
    db.add(r)
    db.commit()
    return {"appointment_id": r.appointment_id, "rating": r.rating, "comment": r.comment}


@router.get("/reviews/mine", summary="Patient: reviews I wrote · Doctor: reviews about me")
def my_reviews(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role == "patient":
        rows = db.query(Review).filter(Review.patient_id == current_user.patient_id).all()
        return [{"appointment_id": r.appointment_id, "rating": r.rating, "comment": r.comment} for r in rows]
    if current_user.role == "doctor":
        rows = (db.query(Review, Patient.full_name).join(Patient, Patient.id == Review.patient_id)
                .filter(Review.doctor_id == current_user.doctor_id)
                .order_by(Review.created_at.desc()).limit(50).all())
        return [{"appointment_id": r.appointment_id, "rating": r.rating, "comment": r.comment,
                 "patient": name, "created_at": r.created_at.isoformat()} for r, name in rows]
    raise ForbiddenError("Reviews are for patients and doctors.")