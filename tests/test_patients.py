"""Tests for patient endpoints."""
import pytest
from tests.conftest import auth_headers, create_admin, create_patient_record


class TestPatientAccess:
    def test_admin_can_list_patients(self, client, db):
        _, token = create_admin(db)
        create_patient_record(db)
        resp = client.get("/api/v1/patients", headers=auth_headers(token))
        assert resp.status_code == 200
        assert "items" in resp.json()

    def test_patient_cannot_list_patients(self, client, db):
        _, _, token = create_patient_record(db)
        resp = client.get("/api/v1/patients", headers=auth_headers(token))
        assert resp.status_code == 403

    def test_patient_can_view_own_profile(self, client, db):
        patient, _, token = create_patient_record(db)
        resp = client.get(f"/api/v1/patients/{patient.id}", headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["id"] == patient.id
        assert "password" not in resp.json()
        assert "password_hash" not in resp.json()

    def test_patient_cannot_view_other_patient(self, client, db):
        patient1, _, _ = create_patient_record(db, email="p1@test.com")
        _, _, token2 = create_patient_record(db, email="p2@test.com", name="Patient Two")
        resp = client.get(f"/api/v1/patients/{patient1.id}", headers=auth_headers(token2))
        assert resp.status_code == 403  # NOT 404

    def test_admin_can_view_any_patient(self, client, db):
        patient, _, _ = create_patient_record(db)
        _, token = create_admin(db)
        resp = client.get(f"/api/v1/patients/{patient.id}", headers=auth_headers(token))
        assert resp.status_code == 200


class TestPatientUpdate:
    def test_patient_can_update_own_profile(self, client, db):
        patient, _, token = create_patient_record(db)
        resp = client.put(f"/api/v1/patients/{patient.id}",
                          json={"full_name": "Updated Name", "contact_number": "+447700900099"},
                          headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["full_name"] == "Updated Name"

    def test_patient_cannot_update_other_patient(self, client, db):
        patient1, _, _ = create_patient_record(db, email="p1@test.com")
        _, _, token2 = create_patient_record(db, email="p2@test.com", name="Patient Two")
        resp = client.put(f"/api/v1/patients/{patient1.id}",
                          json={"full_name": "Hacked Name"},
                          headers=auth_headers(token2))
        assert resp.status_code == 403

    def test_admin_can_update_any_patient(self, client, db):
        patient, _, _ = create_patient_record(db)
        _, token = create_admin(db)
        resp = client.put(f"/api/v1/patients/{patient.id}",
                          json={"contact_number": "+447700900011"},
                          headers=auth_headers(token))
        assert resp.status_code == 200


class TestPatientDeactivate:
    def test_admin_can_deactivate_patient(self, client, db):
        patient, _, _ = create_patient_record(db)
        _, token = create_admin(db)
        resp = client.patch(f"/api/v1/patients/{patient.id}/deactivate",
                            headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["status"] == "inactive"

    def test_patient_cannot_deactivate(self, client, db):
        patient, _, token = create_patient_record(db)
        resp = client.patch(f"/api/v1/patients/{patient.id}/deactivate",
                            headers=auth_headers(token))
        assert resp.status_code == 403


class TestPatientNotFound:
    def test_404_for_nonexistent_patient(self, client, db):
        _, token = create_admin(db)
        resp = client.get("/api/v1/patients/9999", headers=auth_headers(token))
        assert resp.status_code == 404
        assert "error" in resp.json()
