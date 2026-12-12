"""Register / remove this device for push alerts."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.dependencies import get_current_user
from app.models.engagement import PushSubscription
from app.models.user import User

router = APIRouter(prefix="/api/v1/push", tags=["Push alerts"])


class Keys(BaseModel):
    p256dh: str = Field(..., min_length=20, max_length=200)
    auth: str = Field(..., min_length=8, max_length=100)


class Subscription(BaseModel):
    endpoint: str = Field(..., pattern=r"^https://", max_length=1000)
    keys: Keys


class Endpoint(BaseModel):
    endpoint: str = Field(..., max_length=1000)


@router.get("/public-key", summary="VAPID public key (null = push not configured)")
def public_key():
    return {"public_key": settings.VAPID_PUBLIC_KEY if settings.push_enabled else None}


@router.post("/subscribe", summary="Save this device for the signed-in user")
def subscribe(data: Subscription, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sub = db.query(PushSubscription).filter(PushSubscription.endpoint == data.endpoint).first()
    if sub is None:
        sub = PushSubscription(endpoint=data.endpoint)
        db.add(sub)
    sub.user_id, sub.p256dh, sub.auth = current_user.id, data.keys.p256dh, data.keys.auth  # shared device → last login owns it
    db.commit()
    return {"ok": True}


@router.post("/unsubscribe", summary="Stop alerts on this device (called on logout)")
def unsubscribe(data: Endpoint, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    db.query(PushSubscription).filter(
        PushSubscription.endpoint == data.endpoint, PushSubscription.user_id == current_user.id
    ).delete()
    db.commit()
    return {"ok": True}