"""FastAPI application entry point."""
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles

from app.core.exceptions import (
    AppError,
    app_error_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.routers import (
    auth, patients, doctors, appointments, dashboard, frontend,
    visit_notes, search, queue, history, notifications,
    public, reviews, leaves, enquiries, profile, insights,
    push, payments, jobs,
)
from app.services import push as push_alerts  # noqa: F401,E402 — registers 'every notification → phone push' hook


# ---------------------------------------------------------------------------
# Lifespan (replaces deprecated on_event)
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the database on startup."""
    from app.config import settings
    from app.db import SessionLocal, init_db
    init_db()
    if settings.SEED_DEMO_DATA:
        from app.models.user import User
        with SessionLocal() as db:
            empty = db.query(User).first() is None
        if empty:  # never wipe a DB that already has users
            from seed import seed
            seed()
        from app.services.demo_profiles import ensure_demo_profiles
        with SessionLocal() as db:
            ensure_demo_profiles(db)  # adds bios/fees etc. to demo accounts that don't have one yet
    if settings.ADMIN_PASSWORD:  # live site: replace the demo admin password
        from app.core.security import hash_password, verify_password
        from app.models.user import User
        with SessionLocal() as db:
            for admin in db.query(User).filter(User.role == "admin").all():
                if not verify_password(settings.ADMIN_PASSWORD, admin.password_hash):
                    admin.password_hash = hash_password(settings.ADMIN_PASSWORD)
            db.commit()
    yield


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------

app = FastAPI(
    title="MediCare Clinic — Healthcare Appointment Management System",
    description=(
        "A professional healthcare appointment booking system with JWT authentication, "
        "role-based access control, conflict detection, and a full browser frontend."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ---------------------------------------------------------------------------
# Static files
# ---------------------------------------------------------------------------
static_path = Path(__file__).parent.parent / "static"
app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------
app.add_exception_handler(AppError, app_error_handler)  # type: ignore
app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore
app.add_exception_handler(Exception, unhandled_exception_handler)  # type: ignore

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(frontend.router)           # HTML pages (must be first for / route)
app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(doctors.router)
app.include_router(appointments.router)
app.include_router(dashboard.router)
app.include_router(visit_notes.router)
app.include_router(search.router)
app.include_router(queue.router)
app.include_router(history.router)
app.include_router(notifications.router)
app.include_router(public.router)
app.include_router(reviews.router)
app.include_router(leaves.router)
app.include_router(enquiries.router)
app.include_router(profile.router)
app.include_router(insights.router)
app.include_router(push.router)
app.include_router(payments.router)
app.include_router(jobs.router)