"""
Test configuration — uses an isolated in-memory SQLite DB.
NEVER touches the development medicare.db.
"""
import pytest
from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import sessionmaker

# IMPORTANT: Import all models BEFORE importing Base so metadata is populated
from app.models.user import User
from app.models.patient import Patient
from app.models.doctor import Doctor
from app.models.appointment import Appointment

from app.db import Base, get_db
from app.main import app
from app.core.security import hash_password

# ── In-memory SQLite with shared connection (StaticPool) ────────────────────
# Using StaticPool ensures all sessions share the same in-memory database.
engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def reset_db():
    """Drop and recreate all tables on the shared TEST engine before each test."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── Helpers ──────────────────────────────────────────────────────────────────

def create_admin(db) -> tuple[User, str]:
    """Create an admin user and return (user, token)."""
    user = User(
        email="admin@test.com",
        password_hash=hash_password("Admin@123"),
        role="admin",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    from app.core.security import create_access_token
    token = create_access_token({"user_id": user.id, "role": "admin", "email": user.email})
    return user, token


def create_patient_record(db, email="patient@test.com", name="Test Patient") -> tuple[Patient, User, str]:
    """Create a patient with linked user and return (patient, user, token)."""
    from datetime import datetime
    patient = Patient(
        full_name=name,
        date_of_birth=date(1990, 1, 1),
        gender="male",
        contact_number="+447700900001",
        email=email,
        allergies=None,
        registration_date=datetime.utcnow(),
        status="active",
    )
    db.add(patient)
    db.flush()

    user = User(
        email=email,
        password_hash=hash_password("Patient@123"),
        role="patient",
        patient_id=patient.id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(patient)
    db.refresh(user)

    from app.core.security import create_access_token
    token = create_access_token({
        "user_id": user.id, "role": "patient",
        "email": user.email, "patient_id": patient.id
    })
    return patient, user, token


def create_doctor_record(db, name="Dr. Test", specialization="General Medicine",
                          start="09:00", end="17:00",
                          days="Monday,Tuesday,Wednesday,Thursday,Friday") -> Doctor:
    """Create and return an active doctor."""
    doctor = Doctor(
        full_name=name,
        specialization=specialization,
        contact_number="+447700900099",
        working_start_time=start,
        working_end_time=end,
        working_days=days,
        status="active",
    )
    db.add(doctor)
    db.commit()
    db.refresh(doctor)
    return doctor


def get_next_monday() -> date:
    """Return the date of next Monday (or today if today is Monday)."""
    today = date.today()
    days_ahead = (0 - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    return today + timedelta(days=days_ahead)


def get_next_weekday(weekday: int) -> date:
    """Return the next occurrence of weekday (0=Mon, 6=Sun)."""
    today = date.today()
    days_ahead = (weekday - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    return today + timedelta(days=days_ahead)


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
