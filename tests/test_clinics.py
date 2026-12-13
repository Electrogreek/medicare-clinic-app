"""Multi-clinic: sign-up, tenant isolation, plan limits, Pro billing, public page, schema upgrade."""
import hashlib
import hmac
from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine, inspect, text

from app.config import settings
from app.models.appointment import Appointment
from app.models.clinic import FREE_DOCTOR_LIMIT
from app.routers import clinics as clinics_router
from tests.conftest import auth_headers, create_patient_record

ALL_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _signup(client, name="Sharma Clinic", email="owner@sharma.com"):
    r = client.post("/api/v1/clinics/signup", json={
        "clinic_name": name, "city": "Pune", "phone": "98765 43210", "email": email, "password": "Clinic@123"})
    assert r.status_code == 201, r.text
    return r.json()


def _add_doctor(client, token, n=1, **kw):
    body = {"full_name": f"Dr. Test {n}", "specialization": "General Medicine", "contact_number": "9876500000",
            "working_start_time": "00:00", "working_end_time": "23:30", "working_days": ALL_DAYS,
            "consultation_fee": 400, "email": f"doc{n}.{token[-6:]}@x.com", "password": "Doctor@123", **kw}
    return client.post("/api/v1/clinic/doctors", json=body, headers=auth_headers(token))


def _appt(db, patient, doctor_id, days=0, hour=23):
    a = Appointment(patient_id=patient.id, doctor_id=doctor_id, appointment_date=date.today() + timedelta(days=days),
                    start_time=f"{hour:02d}:00", end_time=f"{hour:02d}:30", reason="Fever", status="scheduled")
    db.add(a)
    db.commit()
    db.refresh(a)
    return a


@pytest.fixture
def two_clinics(client, db):
    a, b = _signup(client, "Alpha Clinic", "a@alpha.com"), _signup(client, "Beta Clinic", "b@beta.com")
    da = _add_doctor(client, a["access_token"], 1).json()
    db_ = _add_doctor(client, b["access_token"], 2).json()
    patient, _, ptoken = create_patient_record(db)
    return {"a": a["access_token"], "b": b["access_token"], "doc_a": da["id"], "doc_b": db_["id"],
            "patient": patient, "ptoken": ptoken}


class TestSignup:
    def test_creates_clinic_and_logs_in(self, client):
        r = _signup(client)
        assert r["slug"] == "sharma-clinic"
        me = client.get("/api/v1/clinic/me", headers=auth_headers(r["access_token"])).json()
        assert me["name"] == "Sharma Clinic" and me["is_pro"] is False and me["doctor_limit"] == FREE_DOCTOR_LIMIT

    def test_slug_is_unique(self, client):
        _signup(client, "Care Clinic", "x@a.com")
        assert _signup(client, "Care Clinic", "y@a.com")["slug"] == "care-clinic-2"

    def test_duplicate_email_rejected(self, client):
        _signup(client, email="dup@a.com")
        r = client.post("/api/v1/clinics/signup", json={"clinic_name": "Other", "city": "Pune", "phone": "9876543210",
                                                        "email": "DUP@a.com", "password": "Clinic@123"})
        assert r.json()["error"]["code"] == "EMAIL_TAKEN"

    def test_bad_phone_rejected(self, client):
        r = client.post("/api/v1/clinics/signup", json={"clinic_name": "Other", "city": "Pune", "phone": "123",
                                                        "email": "p@a.com", "password": "Clinic@123"})
        assert r.status_code == 422

    def test_honeypot(self, client):
        r = client.post("/api/v1/clinics/signup", json={"clinic_name": "Bot", "city": "Pune", "phone": "9876543210",
                                                        "email": "bot@a.com", "password": "Clinic@123", "website": "x"})
        assert r.status_code >= 400


class TestIsolation:
    def test_sees_only_own_doctors(self, client, two_clinics):
        names = [d["full_name"] for d in client.get("/api/v1/clinic/doctors", headers=auth_headers(two_clinics["a"])).json()]
        assert names == ["Dr. Test 1"]

    def test_sees_only_own_appointments(self, client, db, two_clinics):
        _appt(db, two_clinics["patient"], two_clinics["doc_a"], days=1)
        _appt(db, two_clinics["patient"], two_clinics["doc_b"], days=1)
        rows = client.get("/api/v1/clinic/appointments?when=upcoming", headers=auth_headers(two_clinics["a"])).json()
        assert {r["doctor_id"] for r in rows} == {two_clinics["doc_a"]}

    def test_cannot_cancel_other_clinics_appointment(self, client, db, two_clinics):
        other = _appt(db, two_clinics["patient"], two_clinics["doc_b"], days=1)
        r = client.post(f"/api/v1/clinic/appointments/{other.id}/cancel", headers=auth_headers(two_clinics["a"]))
        assert r.status_code == 404
        db.refresh(other)
        assert other.status == "scheduled"

    def test_cannot_touch_other_clinics_doctor(self, client, two_clinics):
        r = client.patch(f"/api/v1/clinic/doctors/{two_clinics['doc_b']}/deactivate", headers=auth_headers(two_clinics["a"]))
        assert r.status_code == 404

    def test_queue_scoped_and_checkin_blocked(self, client, db, two_clinics):
        mine = _appt(db, two_clinics["patient"], two_clinics["doc_a"])
        other = _appt(db, two_clinics["patient"], two_clinics["doc_b"], hour=22)
        q = client.get("/api/v1/queue/today", headers=auth_headers(two_clinics["a"])).json()
        assert [r["id"] for r in q] == [mine.id]
        assert client.post(f"/api/v1/queue/{other.id}/check-in", headers=auth_headers(two_clinics["a"])).status_code == 403
        assert client.post(f"/api/v1/queue/{mine.id}/check-in", headers=auth_headers(two_clinics["a"])).status_code == 200

    @pytest.mark.parametrize("path", [
        "/api/v1/patients", "/api/v1/appointments", "/api/v1/doctors", "/api/v1/dashboard/admin",
        "/api/v1/search?q=a", "/api/v1/insights/admin", "/api/v1/enquiries",
    ])
    def test_older_apis_closed_to_clinic_admin(self, client, two_clinics, path):
        assert client.get(path, headers=auth_headers(two_clinics["a"])).status_code == 403

    def test_cancel_notifies_patient(self, client, db, two_clinics):
        from app.models.notification import Notification
        from app.models.user import User
        a = _appt(db, two_clinics["patient"], two_clinics["doc_a"], days=1)
        client.post(f"/api/v1/clinic/appointments/{a.id}/cancel", headers=auth_headers(two_clinics["a"]))
        uid = db.query(User).filter(User.patient_id == two_clinics["patient"].id).one().id
        assert any("Cancelled by clinic" in n.message for n in db.query(Notification).filter_by(user_id=uid))

    def test_other_clinic_admin_not_notified(self, client, db, two_clinics):
        from app.models.notification import Notification
        from app.models.user import User
        _appt_obj = _appt(db, two_clinics["patient"], two_clinics["doc_a"], days=1)
        client.post(f"/api/v1/clinic/appointments/{_appt_obj.id}/cancel", headers=auth_headers(two_clinics["a"]))
        beta = db.query(User).filter(User.email == "b@beta.com").one()
        assert db.query(Notification).filter_by(user_id=beta.id).count() == 0


class TestDoctorsAndPlan:
    def test_added_doctor_can_log_in(self, client):
        t = _signup(client)["access_token"]
        _add_doctor(client, t, 7, email="newdoc@x.com")
        r = client.post("/api/v1/auth/login", json={"email": "newdoc@x.com", "password": "Doctor@123"})
        assert r.status_code == 200

    def test_free_plan_limit(self, client):
        t = _signup(client)["access_token"]
        for n in range(FREE_DOCTOR_LIMIT):
            assert _add_doctor(client, t, n).status_code == 201
        r = _add_doctor(client, t, 99)
        assert r.status_code == 400 and r.json()["error"]["code"] == "PLAN_LIMIT"

    def test_deactivated_doctor_cannot_log_in(self, client):
        t = _signup(client)["access_token"]
        d = _add_doctor(client, t, 5, email="gone@x.com").json()
        client.patch(f"/api/v1/clinic/doctors/{d['id']}/deactivate", headers=auth_headers(t))
        assert client.post("/api/v1/auth/login", json={"email": "gone@x.com", "password": "Doctor@123"}).status_code == 401

    def test_pro_upgrade_flow(self, client, monkeypatch):
        monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_k")
        monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "secret")
        monkeypatch.setattr(clinics_router, "create_razorpay_order", lambda amount, receipt: "order_pro1")
        t = _signup(client)["access_token"]
        o = client.post("/api/v1/clinic/upgrade/order", headers=auth_headers(t)).json()
        assert o["amount"] == 99900
        sig = hmac.new(b"secret", b"order_pro1|pay_9", hashlib.sha256).hexdigest()
        bad = client.post("/api/v1/clinic/upgrade/verify", headers=auth_headers(t),
                          json={"razorpay_order_id": "order_pro1", "razorpay_payment_id": "pay_9", "razorpay_signature": "x" * 64})
        assert bad.status_code == 400
        me = client.post("/api/v1/clinic/upgrade/verify", headers=auth_headers(t),
                         json={"razorpay_order_id": "order_pro1", "razorpay_payment_id": "pay_9", "razorpay_signature": sig}).json()
        assert me["is_pro"] is True and me["doctor_limit"] is None
        for n in range(FREE_DOCTOR_LIMIT + 1):
            assert _add_doctor(client, t, 50 + n).status_code == 201

    def test_patient_cannot_use_clinic_api(self, client, db):
        _, _, ptoken = create_patient_record(db)
        assert client.get("/api/v1/clinic/me", headers=auth_headers(ptoken)).status_code == 403


class TestPublic:
    def test_public_page_and_doctors_filter(self, client, two_clinics):
        page = client.get("/c/alpha-clinic")
        assert page.status_code == 200 and "Alpha Clinic" in page.text
        docs = client.get("/api/v1/public/doctors?clinic=alpha-clinic").json()
        assert [d["full_name"] for d in docs] == ["Dr. Test 1"] and docs[0]["clinic"] == "Alpha Clinic"
        assert "contact_number" not in docs[0]  # public API never exposes phone numbers

    def test_unknown_clinic_404(self, client):
        assert client.get("/c/nope").status_code == 404

    def test_pages_render(self, client):
        assert client.get("/for-clinics").status_code == 200
        assert client.get("/clinic/dashboard").status_code == 200


def test_upgrade_schema_on_old_database(tmp_path):
    """A database from before multi-clinic gets the new columns and a default clinic, keeping its doctors."""
    from app.db import upgrade_schema
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE clinics (id INTEGER PRIMARY KEY, name VARCHAR, slug VARCHAR, city VARCHAR, "
                       "address VARCHAR, phone VARCHAR, pro_until DATETIME, is_active BOOLEAN, created_at DATETIME)"))
        c.execute(text("CREATE TABLE doctors (id INTEGER PRIMARY KEY, full_name VARCHAR)"))
        c.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR)"))
        c.execute(text("INSERT INTO doctors (full_name) VALUES ('Dr. Old')"))
    upgrade_schema(eng)
    upgrade_schema(eng)  # second run is a no-op
    assert "clinic_id" in {col["name"] for col in inspect(eng).get_columns("users")}
    with eng.connect() as c:
        assert c.execute(text("SELECT slug FROM clinics")).scalars().all() == ["medicare"]
        assert c.execute(text("SELECT clinic_id FROM doctors")).scalar() == 1