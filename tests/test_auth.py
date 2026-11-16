"""Tests for authentication endpoints."""
import pytest
from tests.conftest import auth_headers, create_admin, create_patient_record


class TestRegister:
    def test_register_success(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "full_name": "Alice Test",
            "date_of_birth": "1990-05-15",
            "gender": "female",
            "contact_number": "+447700900001",
            "email": "alice@test.com",
            "password": "Password@1",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["email"] == "alice@test.com"
        assert "password" not in data
        assert "password_hash" not in data

    def test_register_duplicate_email(self, client):
        payload = {
            "full_name": "Alice Test", "date_of_birth": "1990-05-15",
            "gender": "female", "contact_number": "+447700900001",
            "email": "alice@test.com", "password": "Password@1",
        }
        client.post("/api/v1/auth/register", json=payload)
        resp = client.post("/api/v1/auth/register", json=payload)
        assert resp.status_code == 409
        assert "error" in resp.json()

    def test_register_invalid_email(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "full_name": "Alice Test", "date_of_birth": "1990-05-15",
            "gender": "female", "contact_number": "+447700900001",
            "email": "not-an-email", "password": "Password@1",
        })
        assert resp.status_code == 422

    def test_register_future_dob_rejected(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "full_name": "Alice Test", "date_of_birth": "2099-01-01",
            "gender": "female", "contact_number": "+447700900001",
            "email": "alice2@test.com", "password": "Password@1",
        })
        assert resp.status_code == 422

    def test_register_short_password(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "full_name": "Alice Test", "date_of_birth": "1990-05-15",
            "gender": "female", "contact_number": "+447700900001",
            "email": "alice3@test.com", "password": "short",
        })
        assert resp.status_code == 422

    def test_register_missing_field(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "full_name": "Alice Test", "date_of_birth": "1990-05-15",
            "gender": "female",
            # missing contact_number, email, password
        })
        assert resp.status_code == 422


class TestLogin:
    def test_login_success(self, client, db):
        create_patient_record(db)
        resp = client.post("/api/v1/auth/login", json={
            "email": "patient@test.com", "password": "Patient@123"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    def test_login_wrong_password(self, client, db):
        create_patient_record(db)
        resp = client.post("/api/v1/auth/login", json={
            "email": "patient@test.com", "password": "WrongPassword"
        })
        assert resp.status_code == 401
        assert "error" in resp.json()

    def test_login_unknown_email(self, client):
        resp = client.post("/api/v1/auth/login", json={
            "email": "nobody@test.com", "password": "Password@1"
        })
        assert resp.status_code == 401


class TestMe:
    def test_me_without_token_returns_401(self, client):
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == 401
        assert "error" in resp.json()

    def test_me_with_invalid_token_returns_401(self, client):
        resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.token.here"})
        assert resp.status_code == 401

    def test_me_admin(self, client, db):
        _, token = create_admin(db)
        resp = client.get("/api/v1/auth/me", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["role"] == "admin"
        assert "password" not in data

    def test_me_patient(self, client, db):
        _, user, token = create_patient_record(db)
        resp = client.get("/api/v1/auth/me", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["role"] == "patient"
        assert data["patient_id"] is not None
