"""Phone/desktop push alerts — every in-app Notification is also pushed to the user's devices.

One hook, zero changes elsewhere: when a DB commit contains new Notification rows, they are sent
in a background thread (the request never waits for Google/Apple push servers).
Switched off automatically while VAPID keys are not set.

Generate keys once:  python -m app.services.push
"""
import json
import logging
import threading

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.config import settings
from app.models.engagement import PushSubscription
from app.models.notification import Notification

log = logging.getLogger(__name__)


@event.listens_for(Session, "after_flush")
def _collect(session: Session, _ctx) -> None:
    new = [(n.user_id, n.message) for n in session.new if isinstance(n, Notification)]
    if new:
        session.info.setdefault("push_outbox", []).extend(new)


@event.listens_for(Session, "after_commit")
def _flush_outbox(session: Session) -> None:
    outbox = session.info.pop("push_outbox", None)
    if outbox and settings.push_enabled:
        threading.Thread(target=deliver, args=(outbox,), daemon=True).start()


@event.listens_for(Session, "after_rollback")
def _drop_outbox(session: Session) -> None:
    session.info.pop("push_outbox", None)  # rolled back → nothing happened → nothing to announce


def deliver(outbox: list[tuple[int, str]], session_factory=None) -> int:
    """Send each (user_id, message) to all of that user's devices. Returns pushes sent."""
    from pywebpush import WebPushException, webpush
    from app.db import SessionLocal

    sent = 0
    with (session_factory or SessionLocal)() as db:
        for user_id, message in outbox:
            for sub in db.query(PushSubscription).filter(PushSubscription.user_id == user_id).all():
                try:
                    webpush(
                        subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                        data=json.dumps({"title": "MediCare", "body": message, "url": "/login"}),
                        vapid_private_key=settings.VAPID_PRIVATE_KEY,
                        vapid_claims={"sub": settings.VAPID_SUBJECT},
                        ttl=3600,
                    )
                    sent += 1
                except WebPushException as e:
                    if e.response is not None and e.response.status_code in (404, 410):
                        db.delete(sub)  # phone uninstalled app / revoked permission
                    else:
                        log.warning("push failed for user %s: %s", user_id, e)
        db.commit()
    return sent


def generate_keys() -> tuple[str, str]:
    """(public, private) in the base64url form browsers + pywebpush expect."""
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
    private = b64(key.private_numbers().private_value.to_bytes(32, "big"))
    public = b64(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    return public, private


if __name__ == "__main__":
    pub, priv = generate_keys()
    print(f"VAPID_PUBLIC_KEY={pub}\nVAPID_PRIVATE_KEY={priv}")