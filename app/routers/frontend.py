"""Frontend router — serves Jinja2 HTML templates + the installable-app (PWA) files."""
from pathlib import Path
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models.clinic import FREE_DOCTOR_LIMIT, PRO_PRICE_RUPEES, Clinic

templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))
STATIC = Path(__file__).parent.parent.parent / "static"
router = APIRouter(tags=["Frontend"])


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("landing.html", {"request": request})


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    # Live site: admin quick-login (and its password) is never shown publicly
    return templates.TemplateResponse("auth/login.html", {
        "request": request, "show_admin_demo": settings.APP_ENV != "production",
    })


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse("auth/register.html", {"request": request})


# ── Multi-clinic ─────────────────────────────────────────────

@router.get("/for-clinics", response_class=HTMLResponse)
async def for_clinics(request: Request):
    return templates.TemplateResponse("for_clinics.html", {
        "request": request, "free_doctors": FREE_DOCTOR_LIMIT, "pro_price": PRO_PRICE_RUPEES,
    })


@router.get("/c/{slug}", response_class=HTMLResponse)
def clinic_page(slug: str, request: Request, db: Session = Depends(get_db)):
    # name/city rendered on the server → proper link previews when shared on WhatsApp
    c = db.query(Clinic).filter(Clinic.slug == slug, Clinic.is_active == True).first()  # noqa: E712
    if c is None:
        return templates.TemplateResponse("clinic/not_found.html", {"request": request}, status_code=404)
    return templates.TemplateResponse("clinic/public.html", {"request": request, "clinic": c})


@router.get("/clinic/dashboard", response_class=HTMLResponse)
async def clinic_dashboard(request: Request):
    return templates.TemplateResponse("clinic/dashboard.html", {"request": request})


# ── Installable app (PWA) ────────────────────────────────────
# Service worker must be served from the site root so it controls every page.

@router.get("/sw.js", include_in_schema=False)
async def service_worker():
    return FileResponse(STATIC / "sw.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@router.get("/manifest.webmanifest", include_in_schema=False)
async def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@router.get("/offline", response_class=HTMLResponse, include_in_schema=False)
async def offline(request: Request):
    return templates.TemplateResponse("offline.html", {"request": request})


# ── Admin ────────────────────────────────────────────────────

@router.get("/admin/dashboard", response_class=HTMLResponse)
async def admin_dashboard(request: Request):
    return templates.TemplateResponse("admin/dashboard.html", {"request": request})


@router.get("/admin/doctors", response_class=HTMLResponse)
async def admin_doctors(request: Request):
    return templates.TemplateResponse("admin/doctors.html", {"request": request})


@router.get("/admin/patients", response_class=HTMLResponse)
async def admin_patients(request: Request):
    return templates.TemplateResponse("admin/patients.html", {"request": request})


@router.get("/admin/appointments", response_class=HTMLResponse)
async def admin_appointments(request: Request):
    return templates.TemplateResponse("admin/appointments.html", {"request": request})


# ── Doctor ───────────────────────────────────────────────────

@router.get("/doctor/dashboard", response_class=HTMLResponse)
async def doctor_dashboard(request: Request):
    return templates.TemplateResponse("doctor/dashboard.html", {"request": request})


# ── Patient ──────────────────────────────────────────────────

@router.get("/patient/dashboard", response_class=HTMLResponse)
async def patient_dashboard(request: Request):
    return templates.TemplateResponse("patient/dashboard.html", {"request": request})