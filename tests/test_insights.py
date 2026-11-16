"""Tests for dashboard chart data."""
from datetime import date, timedelta

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment
from app.models.user import User
from tests.conftest import auth_headers, create_admin, create_doctor_record, create_patient_record


def appt(db, p, d, status, days):
    a = Appointment(patient_id=p.id, doctor_id=d.id, appointment_date=date.today() + timedelta(days=days),
                    start_time="10:00", end_time="10:30", reason="Routine checkup", status=status)
    db.add(a); db.commit()


def test_admin_insights(client, db):
    p, _, ptok = create_patient_record(db)
    d = create_doctor_record(db, specialization="Cardiology")
    appt(db, p, d, "completed", -3); appt(db, p, d, "cancelled", -2); appt(db, p, d, "scheduled", 2)
    _, atok = create_admin(db)
    r = client.get("/api/v1/insights/admin", headers=auth_headers(atok)).json()
    assert r["kpis"]["total"] == 3 and r["kpis"]["cancellation_rate"] == 33
    assert len(r["monthly"]) == 6 and len(r["weekday"]) == 7
    assert r["doctors"][str(d.id)]["completed"] == 1 and r["patients"][str(p.id)]["completed"] == 1
    assert r["top_doctors"][0]["id"] == d.id
    assert client.get("/api/v1/insights/admin", headers=auth_headers(ptok)).status_code == 403


def test_me_insights(client, db):
    p, _, ptok = create_patient_record(db)
    d = create_doctor_record(db)
    appt(db, p, d, "completed", -1); appt(db, p, d, "scheduled", 1)
    u = User(email="d@t.com", password_hash=hash_password("Doctor@123"), role="doctor", doctor_id=d.id, is_active=True)
    db.add(u); db.commit(); db.refresh(u)
    dtok = create_access_token({"user_id": u.id, "role": "doctor", "email": "d@t.com", "doctor_id": d.id})
    doc = client.get("/api/v1/insights/me", headers=auth_headers(dtok)).json()
    assert doc["unique_patients"] == 1 and doc["this_week"] == 1 and len(doc["rating_distribution"]) == 5
    pat = client.get("/api/v1/insights/me", headers=auth_headers(ptok)).json()
    assert pat["doctors_seen"] == 1 and sum(s["count"] for s in pat["status"]) == 2
    _, atok = create_admin(db)
    assert client.get("/api/v1/insights/me", headers=auth_headers(atok)).status_code == 403


def test_admin_notified_when_doctor_completes(client, db):
    p, _, _ = create_patient_record(db)
    d = create_doctor_record(db)
    a = Appointment(patient_id=p.id, doctor_id=d.id, appointment_date=date.today(),
                    start_time="10:00", end_time="10:30", reason="Routine checkup", status="scheduled")
    db.add(a); db.commit(); db.refresh(a)
    u = User(email="dd@t.com", password_hash=hash_password("Doctor@123"), role="doctor", doctor_id=d.id, is_active=True)
    db.add(u); db.commit(); db.refresh(u)
    dtok = create_access_token({"user_id": u.id, "role": "doctor", "email": "dd@t.com", "doctor_id": d.id})
    _, atok = create_admin(db)
    assert client.post(f"/api/v1/queue/{a.id}/complete", headers=auth_headers(dtok)).status_code == 200
    items = client.get("/api/v1/notifications", headers=auth_headers(atok)).json()["items"]
    assert any(n["message"].startswith("Visit completed") for n in items)
    # the doctor who did it is not notified about their own action
    mine = client.get("/api/v1/notifications", headers=auth_headers(dtok)).json()["items"]
    assert not any(n["message"].startswith("Visit completed") for n in mine)