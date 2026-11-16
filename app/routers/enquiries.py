"""Admin inbox for contact-form enquiries."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db import get_db
from app.dependencies import require_admin
from app.models.enquiry import Enquiry
from app.models.user import User

router = APIRouter(prefix="/api/v1/enquiries", tags=["Enquiries"])


@router.get("", summary="[Admin] Latest enquiries")
def list_enquiries(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(Enquiry).order_by(Enquiry.is_handled, Enquiry.created_at.desc()).limit(20).all()
    return [{"id": e.id, "name": e.name, "email": e.email, "phone": e.phone, "message": e.message,
             "is_handled": e.is_handled, "created_at": e.created_at.isoformat()} for e in rows]


@router.patch("/{enquiry_id}/handled", summary="[Admin] Mark enquiry handled")
def mark_handled(enquiry_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    e = db.query(Enquiry).filter(Enquiry.id == enquiry_id).first()
    if not e:
        raise NotFoundError("Enquiry", enquiry_id)
    e.is_handled = True
    db.commit()
    return {"ok": True}