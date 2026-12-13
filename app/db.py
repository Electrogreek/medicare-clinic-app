"""Database engine and session configuration."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

url = settings.db_url
is_sqlite = url.startswith("sqlite")

engine = create_engine(
    url,
    # SQLite requires check_same_thread=False for multi-threaded use
    connect_args={"check_same_thread": False} if is_sqlite else {},
    # Postgres on free hosts drops idle connections — test before use
    pool_pre_ping=not is_sqlite,
    echo=(settings.APP_ENV == "development"),
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


def get_db():
    """FastAPI dependency that yields a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(bind=None):
    """Create all tables. Import models before calling this."""
    # Import all models so SQLAlchemy knows about them
    from app.models import (  # noqa: F401
        user, patient, doctor, appointment, visit_note, notification, checkin, review, leave, enquiry, profile,
        engagement, clinic,
    )
    target = bind or engine
    Base.metadata.create_all(bind=target)
    upgrade_schema(target)


def upgrade_schema(target) -> None:
    """Tiny migration for databases created before multi-clinic (create_all never alters old tables).
    Safe to run on every start: each step checks first."""
    from sqlalchemy import inspect, text

    insp = inspect(target)
    with target.begin() as conn:
        for table in ("doctors", "users"):
            if "clinic_id" not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN clinic_id INTEGER REFERENCES clinics(id)"))
        # The original single clinic becomes clinic #1 (its existing doctors move into it)
        if not conn.execute(text("SELECT COUNT(*) FROM clinics")).scalar():
            conn.execute(text("INSERT INTO clinics (name, slug, city, address, phone, is_active, created_at) "
                              "VALUES ('MediCare Clinic', 'medicare', '', '', '', :t, CURRENT_TIMESTAMP)"), {"t": True})
        first = conn.execute(text("SELECT MIN(id) FROM clinics")).scalar()
        if first:
            conn.execute(text("UPDATE doctors SET clinic_id = :c WHERE clinic_id IS NULL"), {"c": first})
    if target.dialect.name == "postgresql":  # native enum: new role value (must run outside a transaction)
        with target.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'clinic_admin'"))