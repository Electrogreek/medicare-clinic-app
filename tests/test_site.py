"""Tests for the public website API, reviews, doctor leave days and enquiries."""
from datetime import date, timedelta

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment
from app.models.user import User
from tests.conftest import auth_headers, create_admin, create_doctor_record, create_patient_record, get_next_weekday


def doctor_token(db, doctor, email):
    u = User(email=email, password_hash=hash_password("Doctor@123"), role="doctor", doctor_id=doctor.id, is_active=True)
    db.add(u); db.commit(); db.refresh(u)
    return create_access_token({"user_id": u.id, "role": "doctor", "email": email, "doctor_id": doctor.id})


def appt(db, p, d, status="completed", day=None, start="10:00"):
    a = Appointment(patient_id=p.id, doctor_id=d.id, appointment_date=day or date.today() - timedelta(days=3),
                    start_time=start, end_time=start[:3] + "30", reason="Routine checkup", status=status)
    db.add(a); db.commit(); db.refresh(a)
    return a


class TestPages:
    def test_home_and_login_routes(self, client):
        assert "Find a doctor" in client.get("/").text
        assert "login-form" in client.get("/login").text


class TestPublicApi:
    def test_doctors_hide_contact_and_show_rating(self, client, db):
        p, _, ptok = create_patient_record(db)
        d = create_doctor_record(db, name="Dr. Star")
        a = appt(db, p, d)
        client.post(f"/api/v1/appointments/{a.id}/review", json={"rating": 4, "comment": "Great"}, headers=auth_headers(ptok))
        docs = client.get("/api/v1/public/doctors").json()
        assert docs[0]["rating"] == 4.0 and docs[0]["review_count"] == 1
        assert "contact_number" not in docs[0]
        s = client.get("/api/v1/public/stats").json()
        assert s["doctors"] == 1 and s["avg_rating"] == 4.0

    def test_reviews_show_first_name_initial_only(self, client, db):
        p, _, ptok = create_patient_record(db, name="Ravi Kumar")
        d = create_doctor_record(db)
        a = appt(db, p, d)
        client.post(f"/api/v1/appointments/{a.id}/review", json={"rating": 5, "comment": "Superb care"}, headers=auth_headers(ptok))
        r = client.get("/api/v1/public/reviews").json()
        assert r[0]["patient"] == "Ravi K."

    def test_enquiry_validation_honeypot_and_admin_inbox(self, client, db):
        ok = {"name": "Asha", "email": "asha@example.com", "message": "Do you take walk-ins?"}
        assert client.post("/api/v1/public/enquiries", json=ok).status_code == 201
        assert client.post("/api/v1/public/enquiries", json={**ok, "message": "short"}).status_code == 422
        assert client.post("/api/v1/public/enquiries", json={**ok, "email": "bad"}).status_code == 422
        assert client.post("/api/v1/public/enquiries", json={**ok, "website": "spam.com"}).status_code == 201
        _, atok = create_admin(db)
        inbox = client.get("/api/v1/enquiries", headers=auth_headers(atok)).json()
        assert len(inbox) == 1  # honeypot one not stored
        assert client.patch(f"/api/v1/enquiries/{inbox[0]['id']}/handled", headers=auth_headers(atok)).status_code == 200
        _, _, ptok = create_patient_record(db)
        assert client.get("/api/v1/enquiries", headers=auth_headers(ptok)).status_code == 403

    def test_enquiry_flood_limited(self, client):
        ok = {"name": "Bot", "email": "same@example.com", "message": "Hello hello hello"}
        codes = [client.post("/api/v1/public/enquiries", json=ok).status_code for _ in range(4)]
        assert codes == [201, 201, 201, 422]


class TestReviews:
    def test_rules(self, client, db):
        p, _, ptok = create_patient_record(db)
        _, _, other = create_patient_record(db, email="o@t.com", name="Other")
        d = create_doctor_record(db)
        done = appt(db, p, d)
        sched = appt(db, p, d, status="scheduled", day=get_next_weekday(0))
        url = f"/api/v1/appointments/{done.id}/review"
        assert client.post(url, json={"rating": 6}, headers=auth_headers(ptok)).status_code == 422
        assert client.post(url, json={"rating": 5}, headers=auth_headers(other)).status_code == 403
        assert client.post(f"/api/v1/appointments/{sched.id}/review", json={"rating": 5}, headers=auth_headers(ptok)).status_code >= 400
        assert client.post(url, json={"rating": 5}, headers=auth_headers(ptok)).status_code == 201
        assert client.post(url, json={"rating": 3}, headers=auth_headers(ptok)).status_code == 409
        dtok = doctor_token(db, d, "doc@t.com")
        mine = client.get("/api/v1/reviews/mine", headers=auth_headers(dtok)).json()
        assert mine[0]["rating"] == 5 and mine[0]["patient"] == "Test Patient"


class TestLeave:
    def test_leave_blocks_booking_and_slots(self, client, db):
        p, _, ptok = create_patient_record(db)
        d = create_doctor_record(db)
        dtok = doctor_token(db, d, "doc@t.com")
        day = get_next_weekday(0)
        r = client.post("/api/v1/leaves", json={"leave_date": str(day), "reason": "Conference"}, headers=auth_headers(dtok))
        assert r.status_code == 201
        assert client.post("/api/v1/leaves", json={"leave_date": str(day)}, headers=auth_headers(dtok)).status_code == 409
        slots = client.get(f"/api/v1/appointments/availability?doctor_id={d.id}&appointment_date={day}", headers=auth_headers(ptok)).json()
        assert slots == []
        b = client.post("/api/v1/appointments", json={"patient_id": p.id, "doctor_id": d.id, "appointment_date": str(day),
                                                     "start_time": "10:00", "reason": "Routine checkup"}, headers=auth_headers(ptok))
        assert b.status_code >= 400 and b.json()["error"]["code"] == "DOCTOR_ON_LEAVE"
        lid = r.json()["id"]
        assert client.delete(f"/api/v1/leaves/{lid}", headers=auth_headers(dtok)).status_code == 200
        assert client.get(f"/api/v1/appointments/availability?doctor_id={d.id}&appointment_date={day}", headers=auth_headers(ptok)).json() != []

    def test_leave_rules(self, client, db):
        d1 = create_doctor_record(db, name="Dr. One"); d2 = create_doctor_record(db, name="Dr. Two")
        t1 = doctor_token(db, d1, "a@t.com"); t2 = doctor_token(db, d2, "b@t.com")
        past = str(date.today() - timedelta(days=1))
        assert client.post("/api/v1/leaves", json={"leave_date": past}, headers=auth_headers(t1)).status_code == 422
        lid = client.post("/api/v1/leaves", json={"leave_date": str(get_next_weekday(1))}, headers=auth_headers(t1)).json()["id"]
        assert client.delete(f"/api/v1/leaves/{lid}", headers=auth_headers(t2)).status_code == 404
        _, _, ptok = create_patient_record(db)
        assert client.post("/api/v1/leaves", json={"leave_date": str(get_next_weekday(1))}, headers=auth_headers(ptok)).status_code == 403