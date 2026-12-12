"""Patient live queue: position, ETA, privacy, and 'you're next' notification."""
from datetime import date

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment
from app.models.notification import Notification
from app.models.user import User
from tests.conftest import auth_headers, create_doctor_record, create_patient_record

ALL_DAYS = "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday,Sunday"


def _appt(db, patient, doctor, start, end):
    a = Appointment(patient_id=patient.id, doctor_id=doctor.id, appointment_date=date.today(),
                    start_time=start, end_time=end, reason="Fever and cough", status="scheduled")
    db.add(a)
    db.commit()
    db.refresh(a)
    return a


def _doctor_token(db, doctor):
    u = User(email="doc@test.com", password_hash=hash_password("Doctor@123"), role="doctor",
             doctor_id=doctor.id, is_active=True)
    db.add(u)
    db.commit()
    return create_access_token({"user_id": u.id, "role": "doctor", "email": u.email, "doctor_id": doctor.id})


def _setup(db):
    doctor = create_doctor_record(db, start="00:00", end="23:30", days=ALL_DAYS)
    p1, _, t1 = create_patient_record(db, email="p1@test.com", name="First Patient")
    p2, _, t2 = create_patient_record(db, email="p2@test.com", name="Second Patient")
    p3, _, t3 = create_patient_record(db, email="p3@test.com", name="Third Patient")
    a1 = _appt(db, p1, doctor, "00:00", "00:30")
    a2 = _appt(db, p2, doctor, "00:30", "01:00")
    a3 = _appt(db, p3, doctor, "01:00", "01:30")
    return doctor, (a1, t1), (a2, t2), (a3, t3)


def test_position_and_eta(client, db):
    doctor, _, _, (a3, t3) = _setup(db)
    r = client.get("/api/v1/queue/my-today", headers=auth_headers(t3))
    assert r.status_code == 200
    [row] = r.json()
    assert row["appointment_id"] == a3.id
    assert row["people_ahead"] == 2
    assert row["avg_consult_minutes"] == 30          # no finished consults yet → slot length
    assert row["wait_minutes"] >= 60 - 1             # 2 ahead × 30 min
    assert row["queue_status"] == "waiting"


def test_response_never_leaks_other_patients(client, db):
    _, _, _, (_, t3) = _setup(db)
    body = client.get("/api/v1/queue/my-today", headers=auth_headers(t3)).text
    assert "First Patient" not in body and "Second Patient" not in body


def test_staff_cannot_use_patient_tracker(client, db):
    doctor, *_ = _setup(db)
    r = client.get("/api/v1/queue/my-today", headers=auth_headers(_doctor_token(db, doctor)))
    assert r.status_code == 403


def test_requires_login(client):
    assert client.get("/api/v1/queue/my-today").status_code == 401


def test_finished_visits_drop_out_and_now_serving(client, db):
    doctor, (a1, _), (a2, _), (a3, t3) = _setup(db)
    dt = _doctor_token(db, doctor)
    assert client.post(f"/api/v1/queue/{a1.id}/start", headers=auth_headers(dt)).status_code == 200
    assert client.post(f"/api/v1/queue/{a1.id}/complete", headers=auth_headers(dt)).status_code == 200
    assert client.post(f"/api/v1/queue/{a2.id}/start", headers=auth_headers(dt)).status_code == 200
    [row] = client.get("/api/v1/queue/my-today", headers=auth_headers(t3)).json()
    assert row["people_ahead"] == 1
    assert row["now_serving"] == "00:30"
    assert row["avg_consult_minutes"] == 5           # instant consult → clamped to minimum


def test_starting_consult_notifies_next_patient(client, db):
    doctor, (a1, _), (a2, _), _ = _setup(db)
    client.post(f"/api/v1/queue/{a1.id}/start", headers=auth_headers(_doctor_token(db, doctor)))
    p2_user = db.query(User).filter(User.patient_id == a2.patient_id).one()
    msgs = [n.message for n in db.query(Notification).filter(Notification.user_id == p2_user.id)]
    assert any("You're next" in m for m in msgs)


def test_no_visit_today_returns_empty(client, db):
    _, _, token = create_patient_record(db, email="solo@test.com")
    assert client.get("/api/v1/queue/my-today", headers=auth_headers(token)).json() == []