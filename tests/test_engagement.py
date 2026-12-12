"""Push alerts, Razorpay payments, reminder job, WhatsApp number handling."""
import hashlib
import hmac
from datetime import datetime, timedelta

import pytest

from app.config import settings
from app.models.appointment import Appointment
from app.models.engagement import Payment, PushSubscription
from app.models.notification import Notification
from app.models.profile import DoctorProfile
from app.models.user import User
from app.routers import payments as payments_router
from app.services import push as push_service
from app.services import whatsapp
from tests.conftest import TestingSessionLocal, auth_headers, create_doctor_record, create_patient_record

SUB = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc123", "keys": {"p256dh": "B" * 87, "auth": "a" * 22}}


def _appt(db, patient, doctor, when: datetime, fee: int | None = 500):
    a = Appointment(patient_id=patient.id, doctor_id=doctor.id, appointment_date=when.date(),
                    start_time=when.strftime("%H:%M"), end_time=(when + timedelta(minutes=30)).strftime("%H:%M"),
                    reason="Routine checkup", status="scheduled",
                    created_at=datetime.utcnow() - timedelta(days=2))
    db.add(a)
    if fee is not None:
        db.add(DoctorProfile(doctor_id=doctor.id, consultation_fee=fee))
    db.commit()
    db.refresh(a)
    return a


# ── Push ─────────────────────────────────────────────────────

class TestPush:
    def test_public_key_null_when_off(self, client, monkeypatch):
        monkeypatch.setattr(settings, "VAPID_PUBLIC_KEY", "")
        assert client.get("/api/v1/push/public-key").json() == {"public_key": None}

    def test_subscribe_and_unsubscribe(self, client, db):
        _, user, token = create_patient_record(db)
        assert client.post("/api/v1/push/subscribe", json=SUB, headers=auth_headers(token)).status_code == 200
        assert client.post("/api/v1/push/subscribe", json=SUB, headers=auth_headers(token)).status_code == 200  # no duplicate
        assert db.query(PushSubscription).filter_by(user_id=user.id).count() == 1
        client.post("/api/v1/push/unsubscribe", json={"endpoint": SUB["endpoint"]}, headers=auth_headers(token))
        assert db.query(PushSubscription).count() == 0

    def test_shared_device_moves_to_new_login(self, client, db):
        _, u1, t1 = create_patient_record(db, email="a@test.com")
        _, u2, t2 = create_patient_record(db, email="b@test.com")
        client.post("/api/v1/push/subscribe", json=SUB, headers=auth_headers(t1))
        client.post("/api/v1/push/subscribe", json=SUB, headers=auth_headers(t2))
        assert db.query(PushSubscription).one().user_id == u2.id

    def test_cannot_unsubscribe_someone_else(self, client, db):
        _, _, t1 = create_patient_record(db, email="a@test.com")
        _, _, t2 = create_patient_record(db, email="b@test.com")
        client.post("/api/v1/push/subscribe", json=SUB, headers=auth_headers(t1))
        client.post("/api/v1/push/unsubscribe", json={"endpoint": SUB["endpoint"]}, headers=auth_headers(t2))
        assert db.query(PushSubscription).count() == 1

    def test_rejects_non_https_endpoint(self, client, db):
        _, _, token = create_patient_record(db)
        bad = {**SUB, "endpoint": "http://evil.example/x"}
        assert client.post("/api/v1/push/subscribe", json=bad, headers=auth_headers(token)).status_code == 422

    def test_notification_commit_queues_push(self, db, monkeypatch):
        _, user, _ = create_patient_record(db)
        captured = []
        monkeypatch.setattr(settings, "VAPID_PUBLIC_KEY", "x")
        monkeypatch.setattr(settings, "VAPID_PRIVATE_KEY", "y")
        monkeypatch.setattr(push_service.threading, "Thread",
                            lambda target, args, daemon: type("T", (), {"start": lambda s: captured.extend(args[0])})())
        db.add(Notification(user_id=user.id, message="Hello"))
        db.commit()
        assert captured == [(user.id, "Hello")]

    def test_rollback_sends_nothing(self, db, monkeypatch):
        _, user, _ = create_patient_record(db)
        captured = []
        monkeypatch.setattr(settings, "VAPID_PUBLIC_KEY", "x")
        monkeypatch.setattr(settings, "VAPID_PRIVATE_KEY", "y")
        monkeypatch.setattr(push_service.threading, "Thread",
                            lambda target, args, daemon: type("T", (), {"start": lambda s: captured.extend(args[0])})())
        db.add(Notification(user_id=user.id, message="Hello"))
        db.flush()
        db.rollback()
        db.commit()
        assert captured == []

    def test_deliver_removes_dead_devices(self, db, monkeypatch):
        import pywebpush
        _, user, _ = create_patient_record(db)
        db.add(PushSubscription(user_id=user.id, endpoint=SUB["endpoint"], p256dh="p", auth="a"))
        db.commit()
        gone = type("R", (), {"status_code": 410})()
        def fake(**kw):
            raise pywebpush.WebPushException("gone", response=gone)
        monkeypatch.setattr(pywebpush, "webpush", fake)
        assert push_service.deliver([(user.id, "x")], TestingSessionLocal) == 0
        db.expire_all()
        assert db.query(PushSubscription).count() == 0

    def test_generated_keys_shape(self):
        pub, priv = push_service.generate_keys()
        assert len(pub) == 87 and len(priv) == 43


# ── Payments ─────────────────────────────────────────────────

@pytest.fixture
def razorpay_on(monkeypatch):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "secret")
    monkeypatch.setattr(payments_router, "create_razorpay_order", lambda amount, receipt: f"order_{receipt}")


def _sign(order_id, payment_id, secret="secret"):
    return hmac.new(secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()


class TestPayments:
    def test_off_without_keys(self, client, db, monkeypatch):
        monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
        patient, _, token = create_patient_record(db)
        a = _appt(db, patient, create_doctor_record(db), datetime.now() + timedelta(days=3))
        assert client.get("/api/v1/payments/mine", headers=auth_headers(token)).json()["enabled"] is False
        r = client.post("/api/v1/payments/order", json={"appointment_id": a.id}, headers=auth_headers(token))
        assert r.status_code == 400

    def test_full_flow(self, client, db, razorpay_on):
        patient, _, token = create_patient_record(db)
        a = _appt(db, patient, create_doctor_record(db), datetime.now() + timedelta(days=3), fee=800)
        o = client.post("/api/v1/payments/order", json={"appointment_id": a.id}, headers=auth_headers(token)).json()
        assert o["amount"] == 80000 and o["key_id"] == "rzp_test_key"   # ₹800 in paise, price from server
        body = {"razorpay_order_id": o["order_id"], "razorpay_payment_id": "pay_1",
                "razorpay_signature": _sign(o["order_id"], "pay_1")}
        assert client.post("/api/v1/payments/verify", json=body, headers=auth_headers(token)).status_code == 200
        assert client.get("/api/v1/payments/mine", headers=auth_headers(token)).json()["paid"] == [a.id]
        again = client.post("/api/v1/payments/order", json={"appointment_id": a.id}, headers=auth_headers(token))
        assert again.status_code == 400 and again.json()["error"]["code"] == "ALREADY_PAID"

    def test_forged_signature_rejected(self, client, db, razorpay_on):
        patient, _, token = create_patient_record(db)
        a = _appt(db, patient, create_doctor_record(db), datetime.now() + timedelta(days=3))
        o = client.post("/api/v1/payments/order", json={"appointment_id": a.id}, headers=auth_headers(token)).json()
        body = {"razorpay_order_id": o["order_id"], "razorpay_payment_id": "pay_1",
                "razorpay_signature": _sign(o["order_id"], "pay_1", secret="guess")}
        r = client.post("/api/v1/payments/verify", json=body, headers=auth_headers(token))
        assert r.status_code == 400
        assert db.query(Payment).one().status == "created"

    def test_cannot_pay_for_someone_else(self, client, db, razorpay_on):
        p1, _, _ = create_patient_record(db, email="a@test.com")
        _, _, t2 = create_patient_record(db, email="b@test.com")
        a = _appt(db, p1, create_doctor_record(db), datetime.now() + timedelta(days=3))
        assert client.post("/api/v1/payments/order", json={"appointment_id": a.id}, headers=auth_headers(t2)).status_code == 403

    def test_no_fee_means_pay_at_clinic(self, client, db, razorpay_on):
        patient, _, token = create_patient_record(db)
        a = _appt(db, patient, create_doctor_record(db), datetime.now() + timedelta(days=3), fee=None)
        r = client.post("/api/v1/payments/order", json={"appointment_id": a.id}, headers=auth_headers(token))
        assert r.json()["error"]["code"] == "NO_FEE"


# ── Reminder job ─────────────────────────────────────────────

class TestReminders:
    @pytest.fixture(autouse=True)
    def _key(self, monkeypatch):
        monkeypatch.setattr(settings, "CRON_SECRET", "cron-secret")

    def _run(self, client, key="cron-secret"):
        return client.post("/api/v1/jobs/reminders", headers={"X-Cron-Key": key})

    def test_wrong_or_missing_key(self, client):
        assert self._run(client, key="nope").status_code == 403
        assert client.post("/api/v1/jobs/reminders").status_code == 403

    def test_disabled_without_secret(self, client, monkeypatch):
        monkeypatch.setattr(settings, "CRON_SECRET", "")
        assert self._run(client, key="").status_code == 403

    def test_sends_once(self, client, db):
        patient, user, _ = create_patient_record(db)
        when = (datetime.now() + timedelta(hours=1, minutes=30)).replace(second=0, microsecond=0)
        _appt(db, patient, create_doctor_record(db), when)
        assert self._run(client).json()["reminders"] == 1
        assert self._run(client).json()["reminders"] == 0       # second run: nothing new
        msgs = [n.message for n in db.query(Notification).filter_by(user_id=user.id)]
        assert len(msgs) == 1 and "Reminder" in msgs[0]

    def test_far_future_not_reminded(self, client, db):
        patient, _, _ = create_patient_record(db)
        _appt(db, patient, create_doctor_record(db), datetime.now() + timedelta(days=5))
        assert self._run(client).json()["reminders"] == 0

    def test_whatsapp_called_when_configured(self, client, db, monkeypatch):
        sent = []
        monkeypatch.setattr(whatsapp, "send_reminder", lambda phone, params: sent.append((phone, params)) or True)
        patient, _, _ = create_patient_record(db)
        when = datetime.now() + timedelta(hours=5)
        _appt(db, patient, create_doctor_record(db), when)
        assert self._run(client).json()["whatsapp"] == 1
        assert sent[0][1][0] == "Test"  # first name


@pytest.mark.parametrize("raw,out", [
    ("98765 43210", "919876543210"), ("+91-98765-43210", "919876543210"),
    ("09876543210", "919876543210"), ("+447700900001", "447700900001"), ("123", None), ("", None),
])
def test_phone_normalising(raw, out):
    assert whatsapp.to_e164_india(raw) == out


def test_whatsapp_off_without_keys(monkeypatch):
    monkeypatch.setattr(settings, "WHATSAPP_TOKEN", "")
    assert whatsapp.send_reminder("9876543210", ["a", "b", "c", "d"]) is False