"""Tests for doctor endpoints."""
import pytest
from tests.conftest import auth_headers, create_admin, create_patient_record, create_doctor_record


DOCTOR_PAYLOAD = {
    "full_name": "Dr. Test Doctor",
    "specialization": "Cardiology",
    "contact_number": "+447700900099",
    "working_start_time": "09:00",
    "working_end_time": "17:00",
    "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
}


class TestDoctorCreate:
    def test_admin_can_create_doctor(self, client, db):
        _, token = create_admin(db)
        resp = client.post("/api/v1/doctors", json=DOCTOR_PAYLOAD, headers=auth_headers(token))
        assert resp.status_code == 201
        data = resp.json()
        assert data["full_name"] == "Dr. Test Doctor"
        assert data["status"] == "active"

    def test_patient_cannot_create_doctor(self, client, db):
        _, _, token = create_patient_record(db)
        resp = client.post("/api/v1/doctors", json=DOCTOR_PAYLOAD, headers=auth_headers(token))
        assert resp.status_code == 403

    def test_unauthenticated_cannot_create_doctor(self, client):
        resp = client.post("/api/v1/doctors", json=DOCTOR_PAYLOAD)
        assert resp.status_code == 401

    def test_invalid_specialization_rejected(self, client, db):
        _, token = create_admin(db)
        payload = {**DOCTOR_PAYLOAD, "specialization": "Astrology"}
        resp = client.post("/api/v1/doctors", json=payload, headers=auth_headers(token))
        assert resp.status_code == 422

    def test_end_before_start_rejected(self, client, db):
        _, token = create_admin(db)
        payload = {**DOCTOR_PAYLOAD, "working_start_time": "17:00", "working_end_time": "09:00"}
        resp = client.post("/api/v1/doctors", json=payload, headers=auth_headers(token))
        assert resp.status_code in (400, 422)


class TestDoctorList:
    def test_admin_can_list_doctors(self, client, db):
        _, token = create_admin(db)
        create_doctor_record(db)
        resp = client.get("/api/v1/doctors", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert data["total"] >= 1

    def test_patient_can_list_doctors(self, client, db):
        _, _, token = create_patient_record(db)
        create_doctor_record(db)
        resp = client.get("/api/v1/doctors", headers=auth_headers(token))
        assert resp.status_code == 200

    def test_filter_by_specialization(self, client, db):
        _, token = create_admin(db)
        create_doctor_record(db, specialization="Cardiology")
        create_doctor_record(db, name="Dr. Skin", specialization="Dermatology")
        resp = client.get("/api/v1/doctors?specialization=Cardiology", headers=auth_headers(token))
        data = resp.json()
        assert all(d["specialization"] == "Cardiology" for d in data["items"])

    def test_pagination_max_page_size(self, client, db):
        _, token = create_admin(db)
        resp = client.get("/api/v1/doctors?page_size=200", headers=auth_headers(token))
        # Should be capped at 100 or rejected
        assert resp.status_code in (200, 422)


class TestDoctorUpdate:
    def test_admin_can_update_doctor(self, client, db):
        _, token = create_admin(db)
        doctor = create_doctor_record(db)
        resp = client.put(f"/api/v1/doctors/{doctor.id}",
                          json={**DOCTOR_PAYLOAD, "full_name": "Dr. Updated"},
                          headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["full_name"] == "Dr. Updated"

    def test_patient_cannot_update_doctor(self, client, db):
        _, _, token = create_patient_record(db)
        doctor = create_doctor_record(db)
        resp = client.put(f"/api/v1/doctors/{doctor.id}",
                          json=DOCTOR_PAYLOAD, headers=auth_headers(token))
        assert resp.status_code == 403


class TestDoctorDeactivate:
    def test_admin_can_deactivate(self, client, db):
        _, token = create_admin(db)
        doctor = create_doctor_record(db)
        resp = client.patch(f"/api/v1/doctors/{doctor.id}/deactivate",
                            headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["status"] == "inactive"

    def test_patient_cannot_deactivate(self, client, db):
        _, _, token = create_patient_record(db)
        doctor = create_doctor_record(db)
        resp = client.patch(f"/api/v1/doctors/{doctor.id}/deactivate",
                            headers=auth_headers(token))
        assert resp.status_code == 403

    def test_deactivate_preserves_historical_appointments(self, client, db):
        """Deactivating a doctor does NOT cancel their past appointments."""
        from datetime import datetime
        from app.models.appointment import Appointment

        _, token = create_admin(db)
        doctor = create_doctor_record(db)
        patient, _, _ = create_patient_record(db)

        import datetime as dt
        past = dt.date.today() - dt.timedelta(days=7)
        appt = Appointment(
            patient_id=patient.id, doctor_id=doctor.id,
            appointment_date=past, start_time="10:00", end_time="10:30",
            reason="Past appointment", status="completed"
        )
        db.add(appt)
        db.commit()

        resp = client.patch(f"/api/v1/doctors/{doctor.id}/deactivate",
                            headers=auth_headers(token))
        assert resp.status_code == 200

        db.refresh(appt)
        assert appt.status == "completed"  # Not changed
