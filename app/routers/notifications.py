"""In-app notifications for the current user."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models.notification import Notification
from app.models.user import User

router = APIRouter(prefix="/api/v1/notifications", tags=["Notifications"])


@router.get("", summary="Latest notifications + unread count")
def list_notifications(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    q = db.query(Notification).filter(Notification.user_id == current_user.id)
    items = q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(20).all()
    return {
        "unread": q.filter(Notification.is_read == False).count(),  # noqa: E712
        "items": [{"id": n.id, "message": n.message, "is_read": n.is_read,
                   "created_at": n.created_at.isoformat()} for n in items],
    }


@router.post("/read-all", summary="Mark all as read")
def read_all(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read == False  # noqa: E712
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}