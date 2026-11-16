"""Tests for extended profiles and password change."""
from app.core.security import create_access_token, hash_password
from app.models.user import User
from tests.conftest import auth_headers, create_admin, create_doctor_record, create_patient_record


def doctor_token(db, doctor, email="doc@t.com", pw="Doctor@123"):
    u = User(email=email, password_hash=hash_password(pw), role="doctor", doctor_id=doctor.id, is_active=True)
    db.add(u); db.commit(); db.refresh(u)
    return create_access_token({"user_id": u.id, "role": "doctor", "email": email, "doctor_id": doctor.id})


DOC = {"contact_number": "+919876543210", "bio": "Heart specialist", "qualifications": "MBBS, MD",
       "experience_years": 12, "languages": "English, Hindi", "consultation_fee": 800}


class TestDoctorProfile:
    def test_get_and_update(self, client, db):
        d = create_doctor_record(db)
        H = auth_headers(doctor_token(db, d))
        me = client.get("/api/v1/profile/me", headers=H).json()
        assert me["role"] == "doctor" and me["bio"] == "" and me["stats"]["review_count"] == 0
        r = client.put("/api/v1/profile/me/doctor", json=DOC, headers=H)
        assert r.status_code == 200 and r.json()["experience_years"] == 12 and r.json()["contact_number"] == "+919876543210"
        pub = client.get("/api/v1/public/doctors").json()[0]
        assert pub["consultation_fee"] == 800 and pub["experience_years"] == 12

    def test_validation_and_role(self, client, db):
        d = create_doctor_record(db)
        H = auth_headers(doctor_token(db, d))
        assert client.put("/api/v1/profile/me/doctor", json={**DOC, "experience_years": 99}, headers=H).status_code == 422
        assert client.put("/api/v1/profile/me/doctor", json={**DOC, "contact_number": "abc"}, headers=H).status_code == 422
        _, _, ptok = create_patient_record(db)
        assert client.put("/api/v1/profile/me/doctor", json=DOC, headers=auth_headers(ptok)).status_code == 403


PAT = {"full_name": "Asha Rao", "contact_number": "+919811112222", "allergies": "Dust", "blood_group": "O+",
       "height_cm": 165, "weight_kg": 60.5, "emergency_name": "Ravi", "emergency_phone": "+919800000000", "address": "Pune"}


class TestPatientProfile:
    def test_get_and_update(self, client, db):
        _, _, tok = create_patient_record(db)
        H = auth_headers(tok)
        r = client.put("/api/v1/profile/me/patient", json=PAT, headers=H)
        assert r.status_code == 200
        me = client.get("/api/v1/profile/me", headers=H).json()
        assert me["full_name"] == "Asha Rao" and me["blood_group"] == "O+" and me["weight_kg"] == 60.5

    def test_validation_and_role(self, client, db):
        _, _, tok = create_patient_record(db)
        H = auth_headers(tok)
        assert client.put("/api/v1/profile/me/patient", json={**PAT, "blood_group": "Z+"}, headers=H).status_code == 422
        assert client.put("/api/v1/profile/me/patient", json={**PAT, "height_cm": 999}, headers=H).status_code == 422
        d = create_doctor_record(db)
        assert client.put("/api/v1/profile/me/patient", json=PAT, headers=auth_headers(doctor_token(db, d))).status_code == 403

    def test_admin_profile(self, client, db):
        _, atok = create_admin(db)
        assert client.get("/api/v1/profile/me", headers=auth_headers(atok)).json()["role"] == "admin"


class TestChangePassword:
    def test_flow(self, client, db):
        d = create_doctor_record(db)
        H = auth_headers(doctor_token(db, d, email="pw@t.com", pw="OldPass@123"))
        url = "/api/v1/profile/change-password"
        assert client.post(url, json={"current_password": "wrong", "new_password": "NewPass@123"}, headers=H).status_code == 422
        assert client.post(url, json={"current_password": "OldPass@123", "new_password": "short"}, headers=H).status_code == 422
        assert client.post(url, json={"current_password": "OldPass@123", "new_password": "OldPass@123"}, headers=H).status_code == 422
        assert client.post(url, json={"current_password": "OldPass@123", "new_password": "NewPass@123"}, headers=H).status_code == 200
        login = lambda p: client.post("/api/v1/auth/login", json={"email": "pw@t.com", "password": p}).status_code
        assert login("OldPass@123") == 401 and login("NewPass@123") == 200