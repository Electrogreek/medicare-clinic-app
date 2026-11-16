"""Chart data for dashboards — admin overview + per-user (doctor / patient) insights.

ponytail: aggregates in Python over the rows involved — simple, DB-agnostic, fine at clinic scale.
"""
from collections import Counter, defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError
from app.db import get_db
from app.dependencies import get_current_user, require_admin
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.profile import DoctorProfile, PatientProfile
from app.models.review import Review
from app.models.user import User

router = APIRouter(prefix="/api/v1/insights", tags=["Insights"])
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
STATUSES = ["scheduled", "completed", "cancelled"]


def month_keys(n: int = 6) -> list[str]:
    y, m = date.today().year, date.today().month
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def monthly(appts) -> list[dict]:
    keys = month_keys()
    c = {k: Counter() for k in keys}
    for a in appts:
        k = a.appointment_date.strftime("%Y-%m")
        if k in c:
            c[k][a.status] += 1
    return [{"month": k, **{s: c[k][s] for s in STATUSES}} for k in keys]


def weekday(appts) -> list[dict]:
    c = Counter(a.appointment_date.weekday() for a in appts if a.status != "cancelled")
    return [{"label": d, "count": c[i]} for i, d in enumerate(WEEKDAYS)]


def status_counts(appts) -> list[dict]:
    c = Counter(a.status for a in appts)
    return [{"label": s, "count": c[s]} for s in STATUSES]


def age_of(dob: date) -> int:
    t = date.today()
    return t.year - dob.year - ((t.month, t.day) < (dob.month, dob.day))


@router.get("/admin", summary="[Admin] All chart data for the admin pages")
def admin_insights(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    appts = db.query(Appointment).all()
    doctors = db.query(Doctor).all()
    patients = db.query(Patient).all()
    today = date.today()

    # ratings per doctor
    ratings = defaultdict(list)
    for r in db.query(Review).all():
        ratings[r.doctor_id].append(r.rating)
    prof = {p.doctor_id: p for p in db.query(DoctorProfile).all()}

    # per-doctor + per-patient stats
    dstat = defaultdict(Counter)
    pstat = defaultdict(lambda: {"total": 0, "completed": 0, "last_visit": None})
    for a in appts:
        dstat[a.doctor_id]["total"] += 1
        dstat[a.doctor_id][a.status] += 1
        if a.status == "scheduled" and a.appointment_date >= today:
            dstat[a.doctor_id]["upcoming"] += 1
        p = pstat[a.patient_id]
        p["total"] += 1
        if a.status == "completed":
            p["completed"] += 1
            if not p["last_visit"] or a.appointment_date.isoformat() > p["last_visit"]:
                p["last_visit"] = a.appointment_date.isoformat()

    def rating(did):
        r = ratings.get(did)
        return round(sum(r) / len(r), 1) if r else None

    doctor_stats = {d.id: {
        "total": dstat[d.id]["total"], "completed": dstat[d.id]["completed"], "upcoming": dstat[d.id]["upcoming"],
        "rating": rating(d.id), "review_count": len(ratings.get(d.id, [])),
        "fee": prof[d.id].consultation_fee if d.id in prof else None,
        "experience": prof[d.id].experience_years if d.id in prof else None,
        "qualifications": prof[d.id].qualifications if d.id in prof else "",
    } for d in doctors}
    top = sorted(doctors, key=lambda d: (dstat[d.id]["completed"], dstat[d.id]["total"], rating(d.id) or 0), reverse=True)[:5]

    # demographics
    ages = [age_of(p.date_of_birth) for p in patients]
    groups = [("0–17", 0, 17), ("18–30", 18, 30), ("31–45", 31, 45), ("46–60", 46, 60), ("60+", 61, 200)]
    blood = Counter(p.blood_group for p in db.query(PatientProfile).all() if p.blood_group)
    keys = month_keys()
    reg = Counter(p.registration_date.strftime("%Y-%m") for p in patients)
    hours = Counter(int(a.start_time[:2]) for a in appts if a.status != "cancelled")

    total = len(appts)
    c = Counter(a.status for a in appts)
    fees = [p.consultation_fee for p in prof.values() if p.consultation_fee is not None]
    all_ratings = [x for r in ratings.values() for x in r]
    this_month = today.strftime("%Y-%m")
    return {
        "monthly": monthly(appts), "weekday": weekday(appts), "status": status_counts(appts),
        "hours": [{"label": f"{h:02d}:00", "count": hours[h]} for h in range(7, 20)],
        "specialization": [{"label": s, "count": n} for s, n in Counter(
            next((d.specialization for d in doctors if d.id == a.doctor_id), "Other") for a in appts).most_common()],
        "gender": [{"label": g, "count": n} for g, n in Counter(p.gender for p in patients).most_common()],
        "age_groups": [{"label": l, "count": sum(lo <= a <= hi for a in ages)} for l, lo, hi in groups],
        "blood_groups": [{"label": g, "count": blood[g]} for g in ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]],
        "new_patients": [{"month": k, "count": reg[k]} for k in keys],
        "top_doctors": [{"id": d.id, "name": d.full_name, "specialization": d.specialization, **doctor_stats[d.id]} for d in top],
        "doctors": doctor_stats,
        "patients": {pid: v for pid, v in pstat.items()},
        "kpis": {
            "completion_rate": round(c["completed"] / total * 100) if total else 0,
            "cancellation_rate": round(c["cancelled"] / total * 100) if total else 0,
            "avg_rating": round(sum(all_ratings) / len(all_ratings), 1) if all_ratings else None,
            "avg_fee": round(sum(fees) / len(fees)) if fees else None,
            "avg_age": round(sum(ages) / len(ages)) if ages else None,
            "new_patients_this_month": reg[this_month],
            "today": sum(a.appointment_date == today and a.status != "cancelled" for a in appts),
            "upcoming": sum(a.appointment_date >= today and a.status == "scheduled" for a in appts),
            "total": total,
        },
    }


@router.get("/me", summary="Chart data for the signed-in doctor or patient")
def my_insights(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    today = date.today()
    if current_user.role == "doctor":
        appts = db.query(Appointment).filter(Appointment.doctor_id == current_user.doctor_id).all()
        dist = Counter(r.rating for r in db.query(Review).filter(Review.doctor_id == current_user.doctor_id).all())
        week_end = today + timedelta(days=7)
        return {
            "role": "doctor", "monthly": monthly(appts), "weekday": weekday(appts), "status": status_counts(appts),
            "rating_distribution": [{"stars": s, "count": dist[s]} for s in (5, 4, 3, 2, 1)],
            "unique_patients": len({a.patient_id for a in appts}),
            "this_week": sum(today <= a.appointment_date < week_end and a.status == "scheduled" for a in appts),
            "booked_days": sorted({a.appointment_date.isoformat() for a in appts
                                   if a.status == "scheduled" and a.appointment_date >= today}),
        }
    if current_user.role == "patient":
        appts = db.query(Appointment).filter(Appointment.patient_id == current_user.patient_id).all()
        spec = Counter(a.doctor.specialization for a in appts if a.doctor and a.status != "cancelled")
        return {
            "role": "patient", "monthly": monthly(appts), "status": status_counts(appts),
            "by_specialization": [{"label": s, "count": n} for s, n in spec.most_common()],
            "doctors_seen": len({a.doctor_id for a in appts if a.status == "completed"}),
        }
    raise ForbiddenError("Use /insights/admin for the admin view.")