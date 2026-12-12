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
        engagement,
    )
    target = bind or engine
    Base.metadata.create_all(bind=target)