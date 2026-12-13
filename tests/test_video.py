"""Video visits: switch online, private join link, time window, who may join, doctor-ready alert."""
from datetime import datetime, timedelta

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment
from app.models.engagement import VideoVisit
from app.models.notification import Notification
from app.models.user import User
from tests.conftest import auth_headers, create_doctor_record, create_patient_record

ALL_DAYS = "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday,Sunday"


def _setup(db, starts_in: timedelta):
    doctor = create_doctor_record(db, start="00:00", end="23:30", days=ALL_DAYS)
    patient, puser, ptoken = create_patient_record(db)
    s = (datetime.now() + starts_in).replace(second=0, microsecond=0)
    a = Appointment(patient_id=patient.id, doctor_id=doctor.id, appointment_date=s.date(),
                    start_time=s.strftime("%H:%M"), end_time=(s + timedelta(minutes=30)).strftime("%H:%M"),
                    reason="Skin rash", status="scheduled")
    db.add(a)
    du = User(email="vdoc@test.com", password_hash=hash_password("Doctor@123"), role="doctor", doctor_id=doctor.id, is_active=True)
    db.add(du)
    db.commit()
    db.refresh(a)
    dtoken = create_access_token({"user_id": du.id, "role": "doctor", "email": du.email})
    return a, puser, ptoken, dtoken


def test_patient_switches_online_and_doctor_sees_it(client, db):
    a, _, pt, dt = _setup(db, timedelta(days=1))
    assert client.post(f"/api/v1/video/{a.id}/online", headers=auth_headers(pt)).status_code == 200
    assert client.get("/api/v1/video/mine", headers=auth_headers(dt)).json()["online"] == [a.id]
    assert client.get("/api/v1/video/mine", headers=auth_headers(pt)).json()["online"] == [a.id]


def test_join_too_early(client, db):
    a, _, pt, _ = _setup(db, timedelta(days=1))
    client.post(f"/api/v1/video/{a.id}/online", headers=auth_headers(pt))
    r = client.get(f"/api/v1/video/{a.id}/join", headers=auth_headers(pt))
    assert r.status_code == 400 and r.json()["error"]["code"] == "TOO_EARLY"


def test_join_in_window_gives_private_room(client, db):
    a, _, pt, dt = _setup(db, timedelta(minutes=5))           # inside the 15-minute window
    client.post(f"/api/v1/video/{a.id}/online", headers=auth_headers(pt))
    room = db.query(VideoVisit).one().room
    assert len(room) > 20                                       # random, unguessable
    pu = client.get(f"/api/v1/video/{a.id}/join", headers=auth_headers(pt)).json()["url"]
    du = client.get(f"/api/v1/video/{a.id}/join", headers=auth_headers(dt)).json()["url"]
    assert room in pu and room in du and "displayName" in du


def test_doctor_join_alerts_patient_once(client, db):
    a, puser, pt, dt = _setup(db, timedelta(minutes=5))
    client.post(f"/api/v1/video/{a.id}/online", headers=auth_headers(pt))
    client.get(f"/api/v1/video/{a.id}/join", headers=auth_headers(dt))
    client.get(f"/api/v1/video/{a.id}/join", headers=auth_headers(dt))
    ready = [n for n in db.query(Notification).filter_by(user_id=puser.id) if "is ready" in n.message]
    assert len(ready) == 1


def test_other_patient_cannot_join_or_switch(client, db):
    a, _, pt, _ = _setup(db, timedelta(days=1))
    client.post(f"/api/v1/video/{a.id}/online", headers=auth_headers(pt))
    _, _, other = create_patient_record(db, email="nosy@test.com")
    assert client.get(f"/api/v1/video/{a.id}/join", headers=auth_headers(other)).status_code == 403
    assert client.post(f"/api/v1/video/{a.id}/online", headers=auth_headers(other)).status_code == 403


def test_admin_cannot_join(client, db):
    a, _, pt, _ = _setup(db, timedelta(minutes=5))
    client.post(f"/api/v1/video/{a.id}/online", headers=auth_headers(pt))
    admin = User(email="adm@test.com", password_hash=hash_password("Admin@1234"), role="admin", is_active=True)
    db.add(admin)
    db.commit()
    token = create_access_token({"user_id": admin.id, "role": "admin", "email": admin.email})
    assert client.get(f"/api/v1/video/{a.id}/join", headers=auth_headers(token)).status_code == 403


def test_switch_back_to_clinic(client, db):
    a, _, pt, _ = _setup(db, timedelta(days=1))
    client.post(f"/api/v1/video/{a.id}/online", headers=auth_headers(pt))
    assert client.delete(f"/api/v1/video/{a.id}/online", headers=auth_headers(pt)).json()["online"] is False
    assert db.query(VideoVisit).count() == 0
    r = client.get(f"/api/v1/video/{a.id}/join", headers=auth_headers(pt))
    assert r.json()["error"]["code"] == "NOT_ONLINE"


def test_past_visit_cannot_go_online(client, db):
    a, _, pt, _ = _setup(db, timedelta(days=-1))
    r = client.post(f"/api/v1/video/{a.id}/online", headers=auth_headers(pt))
    assert r.json()["error"]["code"] == "NOT_SWITCHABLE"