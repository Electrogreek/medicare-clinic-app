"""
Seed script - MediCare Clinic demo data.
20 doctors (4 per specialization), 8 patients, rich appointments, reviews.

Usage:  python seed.py

DEMO CREDENTIALS
----------------
Admin:    admin@medicare.com          / Admin@123
Doctors:  heart.sarah@clinic.com etc. / Doctor@123
Patients: john.doe@example.com etc.   / Patient@123
"""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.db import SessionLocal, init_db
from app.core.security import hash_password
from app.models.user import User
from app.models.patient import Patient
from app.models.doctor import Doctor
from app.models.appointment import Appointment
from app.models.visit_note import VisitNote
from app.models.notification import Notification
from app.models.checkin import AppointmentCheckin
from app.models.review import Review
from app.models.leave import DoctorLeave
from app.models.enquiry import Enquiry


def next_wd(weekday: int) -> date:
    """Return next occurrence of a weekday (0=Mon … 6=Sun)."""
    today = date.today()
    ahead = (weekday - today.weekday()) % 7 or 7
    return today + timedelta(days=ahead)


def seed():
    print("[*] Initialising database …")
    init_db()
    db = SessionLocal()
    try:
        # ── wipe existing data ─────────────────────────────
        print("[~] Clearing existing data …")
        # child rows first (Postgres enforces FKs)
        db.query(Review).delete()
        db.query(DoctorLeave).delete()
        db.query(Enquiry).delete()
        db.query(VisitNote).delete()
        db.query(AppointmentCheckin).delete()
        db.query(Notification).delete()
        db.query(Appointment).delete()
        db.query(User).delete()
        db.query(Patient).delete()
        db.query(Doctor).delete()
        db.commit()

        # ── Admin ──────────────────────────────────────────
        print("[A] Admin …")
        db.add(User(
            email="admin@medicare.com",
            password_hash=hash_password("Admin@123"),
            role="admin", is_active=True,
        ))
        db.commit()

        # ── 20 Doctors (4 per specialization) ─────────────
        print("[D] 20 doctors …")
        DOCTOR_ROWS = [
            # ── Cardiology ──
            {"full_name": "Dr. Sarah Johnson",    "specialization": "Cardiology",
             "contact_number": "+447700900101", "working_start_time": "08:00", "working_end_time": "16:00",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday",
             "email": "heart.sarah@clinic.com"},
            {"full_name": "Dr. David Park",        "specialization": "Cardiology",
             "contact_number": "+447700900102", "working_start_time": "09:00", "working_end_time": "17:00",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday",
             "email": "heart.david@clinic.com"},
            {"full_name": "Dr. Nina Rossi",        "specialization": "Cardiology",
             "contact_number": "+447700900103", "working_start_time": "10:00", "working_end_time": "18:00",
             "working_days": "Tuesday,Wednesday,Thursday,Friday,Saturday",
             "email": "heart.nina@clinic.com"},
            {"full_name": "Dr. Omar Khalid",       "specialization": "Cardiology",
             "contact_number": "+447700900104", "working_start_time": "07:30", "working_end_time": "15:30",
             "working_days": "Monday,Wednesday,Friday,Saturday",
             "email": "heart.omar@clinic.com"},
            # ── Paediatrics ──
            {"full_name": "Dr. Michael Chen",      "specialization": "Paediatrics",
             "contact_number": "+447700900201", "working_start_time": "08:30", "working_end_time": "16:30",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday",
             "email": "kids.michael@clinic.com"},
            {"full_name": "Dr. Priya Sharma",      "specialization": "Paediatrics",
             "contact_number": "+447700900202", "working_start_time": "09:00", "working_end_time": "17:00",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday",
             "email": "kids.priya@clinic.com"},
            {"full_name": "Dr. Tom Bradley",       "specialization": "Paediatrics",
             "contact_number": "+447700900203", "working_start_time": "08:00", "working_end_time": "14:00",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday",
             "email": "kids.tom@clinic.com"},
            {"full_name": "Dr. Amara Osei",        "specialization": "Paediatrics",
             "contact_number": "+447700900204", "working_start_time": "10:00", "working_end_time": "18:00",
             "working_days": "Tuesday,Wednesday,Thursday,Friday",
             "email": "kids.amara@clinic.com"},
            # ── General Medicine ──
            {"full_name": "Dr. Emma Williams",     "specialization": "General Medicine",
             "contact_number": "+447700900301", "working_start_time": "09:00", "working_end_time": "17:30",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday",
             "email": "gp.emma@clinic.com"},
            {"full_name": "Dr. Raj Patel",         "specialization": "General Medicine",
             "contact_number": "+447700900302", "working_start_time": "08:00", "working_end_time": "16:00",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday",
             "email": "gp.raj@clinic.com"},
            {"full_name": "Dr. Claire Dupont",     "specialization": "General Medicine",
             "contact_number": "+447700900303", "working_start_time": "09:30", "working_end_time": "17:30",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday",
             "email": "gp.claire@clinic.com"},
            {"full_name": "Dr. Felix Mwangi",      "specialization": "General Medicine",
             "contact_number": "+447700900304", "working_start_time": "11:00", "working_end_time": "19:00",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday",
             "email": "gp.felix@clinic.com"},
            # ── Dermatology ──
            {"full_name": "Dr. James Patel",       "specialization": "Dermatology",
             "contact_number": "+447700900401", "working_start_time": "10:00", "working_end_time": "18:00",
             "working_days": "Tuesday,Wednesday,Thursday,Friday,Saturday",
             "email": "skin.james@clinic.com"},
            {"full_name": "Dr. Zoe Laurent",       "specialization": "Dermatology",
             "contact_number": "+447700900402", "working_start_time": "09:00", "working_end_time": "17:00",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday",
             "email": "skin.zoe@clinic.com"},
            {"full_name": "Dr. Leon Fischer",      "specialization": "Dermatology",
             "contact_number": "+447700900403", "working_start_time": "08:30", "working_end_time": "16:30",
             "working_days": "Monday,Wednesday,Thursday,Friday",
             "email": "skin.leon@clinic.com"},
            {"full_name": "Dr. Fatima Al-Hassan",  "specialization": "Dermatology",
             "contact_number": "+447700900404", "working_start_time": "10:00", "working_end_time": "17:00",
             "working_days": "Tuesday,Thursday,Friday,Saturday",
             "email": "skin.fatima@clinic.com"},
            # ── Orthopedics ──
            {"full_name": "Dr. Lisa Thompson",     "specialization": "Orthopedics",
             "contact_number": "+447700900501", "working_start_time": "09:00", "working_end_time": "16:00",
             "working_days": "Monday,Wednesday,Friday",
             "email": "bone.lisa@clinic.com"},
            {"full_name": "Dr. Chris Muller",      "specialization": "Orthopedics",
             "contact_number": "+447700900502", "working_start_time": "08:00", "working_end_time": "16:00",
             "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday",
             "email": "bone.chris@clinic.com"},
            {"full_name": "Dr. Yuki Tanaka",       "specialization": "Orthopedics",
             "contact_number": "+447700900503", "working_start_time": "09:00", "working_end_time": "17:00",
             "working_days": "Tuesday,Wednesday,Thursday,Friday,Saturday",
             "email": "bone.yuki@clinic.com"},
            {"full_name": "Dr. Alex Kowalski",     "specialization": "Orthopedics",
             "contact_number": "+447700900504", "working_start_time": "10:30", "working_end_time": "18:30",
             "working_days": "Monday,Tuesday,Thursday,Friday",
             "email": "bone.alex@clinic.com"},
        ]

        doctors = []
        for row in DOCTOR_ROWS:
            email = row.pop("email")
            doc = Doctor(**row, status="active")
            db.add(doc)
            db.flush()
            db.add(User(
                email=email,
                password_hash=hash_password("Doctor@123"),
                role="doctor", doctor_id=doc.id, is_active=True,
            ))
            doctors.append(doc)
        db.commit()
        for d in doctors:
            db.refresh(d)

        # ── 8 Patients ─────────────────────────────────────
        print("[P] 8 patients …")
        PATIENT_ROWS = [
            {"full_name": "John Doe",        "date_of_birth": date(1985,  3, 15), "gender": "male",   "contact_number": "+447700900010", "email": "john.doe@example.com",     "allergies": "Penicillin"},
            {"full_name": "Jane Smith",       "date_of_birth": date(1992,  7, 22), "gender": "female", "contact_number": "+447700900011", "email": "jane.smith@example.com",    "allergies": None},
            {"full_name": "Robert Brown",     "date_of_birth": date(1978, 11,  5), "gender": "male",   "contact_number": "+447700900012", "email": "robert.brown@example.com",  "allergies": "Aspirin, Nuts"},
            {"full_name": "Emily Davis",      "date_of_birth": date(2001,  4, 30), "gender": "female", "contact_number": "+447700900013", "email": "emily.davis@example.com",   "allergies": None},
            {"full_name": "Michael Wilson",   "date_of_birth": date(1965,  9, 18), "gender": "male",   "contact_number": "+447700900014", "email": "michael.wilson@example.com","allergies": "Latex"},
            {"full_name": "Sofia Garcia",     "date_of_birth": date(1998,  1, 10), "gender": "female", "contact_number": "+447700900015", "email": "sofia.garcia@example.com",  "allergies": None},
            {"full_name": "Liam Nguyen",      "date_of_birth": date(1990,  6, 25), "gender": "male",   "contact_number": "+447700900016", "email": "liam.nguyen@example.com",   "allergies": "Peanuts"},
            {"full_name": "Aisha Khan",       "date_of_birth": date(1983,  8,  3), "gender": "female", "contact_number": "+447700900017", "email": "aisha.khan@example.com",    "allergies": None},
        ]

        patients = []
        for row in PATIENT_ROWS:
            p = Patient(**row, registration_date=datetime.utcnow(), status="active")
            db.add(p)
            db.flush()
            db.add(User(
                email=p.email,
                password_hash=hash_password("Patient@123"),
                role="patient", patient_id=p.id, is_active=True,
            ))
            patients.append(p)
        db.commit()
        for p in patients:
            db.refresh(p)

        # ── Appointments ───────────────────────────────────
        print("[S] Appointments …")
        last_week  = date.today() - timedelta(days=7)
        two_weeks  = date.today() - timedelta(days=14)
        mon  = next_wd(0)   # next Monday
        tue  = next_wd(1)   # next Tuesday
        wed  = next_wd(2)   # next Wednesday
        thu  = next_wd(3)   # next Thursday
        fri  = next_wd(4)   # next Friday

        # Helper: index doctors by specialization
        by_spec = {}
        for d in doctors:
            by_spec.setdefault(d.specialization, []).append(d)

        card = by_spec["Cardiology"]
        paed = by_spec["Paediatrics"]
        gp   = by_spec["General Medicine"]
        derm = by_spec["Dermatology"]
        orth = by_spec["Orthopedics"]

        today = date.today()
        appts = [
            # ── today: fills the doctor's queue (Dr. Sarah = card[0]) ──
            {"patient_id": patients[4].id, "doctor_id": card[0].id, "appointment_date": today, "start_time": "13:00", "end_time": "13:30", "reason": "Palpitations review",                "status": "scheduled"},
            {"patient_id": patients[5].id, "doctor_id": card[0].id, "appointment_date": today, "start_time": "13:30", "end_time": "14:00", "reason": "Blood pressure check",               "status": "scheduled"},
            {"patient_id": patients[6].id, "doctor_id": card[0].id, "appointment_date": today, "start_time": "14:00", "end_time": "14:30", "reason": "Follow-up after ECG",                "status": "scheduled"},
            {"patient_id": patients[7].id, "doctor_id": gp[0].id,   "appointment_date": today, "start_time": "10:00", "end_time": "10:30", "reason": "Seasonal flu symptoms",              "status": "scheduled"},
            # ── upcoming: spread across all specializations & doctors ──
            {"patient_id": patients[0].id, "doctor_id": card[0].id, "appointment_date": mon,  "start_time": "09:00", "end_time": "09:30", "reason": "Annual cardiac checkup",            "status": "scheduled"},
            {"patient_id": patients[1].id, "doctor_id": card[1].id, "appointment_date": mon,  "start_time": "10:00", "end_time": "10:30", "reason": "ECG review",                         "status": "scheduled"},
            {"patient_id": patients[2].id, "doctor_id": card[2].id, "appointment_date": tue,  "start_time": "10:00", "end_time": "10:30", "reason": "High blood pressure follow-up",      "status": "scheduled"},
            {"patient_id": patients[3].id, "doctor_id": card[3].id, "appointment_date": wed,  "start_time": "08:00", "end_time": "08:30", "reason": "Chest pain investigation",           "status": "scheduled"},
            {"patient_id": patients[0].id, "doctor_id": paed[0].id, "appointment_date": mon,  "start_time": "11:00", "end_time": "11:30", "reason": "Child wellness visit",               "status": "scheduled"},
            {"patient_id": patients[4].id, "doctor_id": paed[1].id, "appointment_date": tue,  "start_time": "09:00", "end_time": "09:30", "reason": "Vaccination consultation",           "status": "scheduled"},
            {"patient_id": patients[5].id, "doctor_id": paed[2].id, "appointment_date": wed,  "start_time": "08:30", "end_time": "09:00", "reason": "Growth monitoring",                  "status": "scheduled"},
            {"patient_id": patients[6].id, "doctor_id": paed[3].id, "appointment_date": thu,  "start_time": "10:00", "end_time": "10:30", "reason": "Ear infection follow-up",            "status": "scheduled"},
            {"patient_id": patients[1].id, "doctor_id": gp[0].id,   "appointment_date": mon,  "start_time": "12:00", "end_time": "12:30", "reason": "General health consultation",        "status": "scheduled"},
            {"patient_id": patients[2].id, "doctor_id": gp[1].id,   "appointment_date": tue,  "start_time": "11:00", "end_time": "11:30", "reason": "Flu symptoms",                       "status": "scheduled"},
            {"patient_id": patients[3].id, "doctor_id": gp[2].id,   "appointment_date": wed,  "start_time": "10:30", "end_time": "11:00", "reason": "Diabetes management review",         "status": "scheduled"},
            {"patient_id": patients[7].id, "doctor_id": gp[3].id,   "appointment_date": fri,  "start_time": "12:00", "end_time": "12:30", "reason": "Annual physical",                    "status": "scheduled"},
            {"patient_id": patients[4].id, "doctor_id": derm[0].id,  "appointment_date": tue,  "start_time": "10:30", "end_time": "11:00", "reason": "Skin rash examination",              "status": "scheduled"},
            {"patient_id": patients[5].id, "doctor_id": derm[1].id,  "appointment_date": wed,  "start_time": "09:00", "end_time": "09:30", "reason": "Acne treatment follow-up",           "status": "scheduled"},
            {"patient_id": patients[6].id, "doctor_id": derm[2].id,  "appointment_date": thu,  "start_time": "09:00", "end_time": "09:30", "reason": "Eczema management",                  "status": "scheduled"},
            {"patient_id": patients[0].id, "doctor_id": derm[3].id,  "appointment_date": fri,  "start_time": "10:00", "end_time": "10:30", "reason": "Mole screening",                     "status": "scheduled"},
            {"patient_id": patients[5].id, "doctor_id": orth[0].id,  "appointment_date": wed,  "start_time": "09:00", "end_time": "09:30", "reason": "Knee pain follow-up",                "status": "scheduled"},
            {"patient_id": patients[6].id, "doctor_id": orth[1].id,  "appointment_date": mon,  "start_time": "13:00", "end_time": "13:30", "reason": "Lower back pain",                    "status": "scheduled"},
            {"patient_id": patients[7].id, "doctor_id": orth[2].id,  "appointment_date": tue,  "start_time": "11:00", "end_time": "11:30", "reason": "Shoulder injury rehab",              "status": "scheduled"},
            {"patient_id": patients[1].id, "doctor_id": orth[3].id,  "appointment_date": thu,  "start_time": "11:00", "end_time": "11:30", "reason": "Fracture follow-up",                 "status": "scheduled"},
            # ── completed (past) ───────────────────────────
            {"patient_id": patients[0].id, "doctor_id": card[0].id, "appointment_date": last_week, "start_time": "09:00", "end_time": "09:30", "reason": "Blood pressure review",          "status": "completed"},
            {"patient_id": patients[1].id, "doctor_id": gp[0].id,   "appointment_date": last_week, "start_time": "10:00", "end_time": "10:30", "reason": "Headache and dizziness",         "status": "completed"},
            {"patient_id": patients[2].id, "doctor_id": derm[0].id,  "appointment_date": last_week, "start_time": "10:00", "end_time": "10:30", "reason": "Psoriasis review",               "status": "completed"},
            {"patient_id": patients[3].id, "doctor_id": paed[0].id, "appointment_date": last_week, "start_time": "09:00", "end_time": "09:30", "reason": "Routine child check",            "status": "completed"},
            {"patient_id": patients[4].id, "doctor_id": orth[1].id,  "appointment_date": two_weeks, "start_time": "09:00", "end_time": "09:30", "reason": "Post-surgery review",            "status": "completed"},
            {"patient_id": patients[5].id, "doctor_id": gp[2].id,   "appointment_date": two_weeks, "start_time": "10:00", "end_time": "10:30", "reason": "Blood test results",             "status": "completed"},
            # ── cancelled ──────────────────────────────────
            {"patient_id": patients[2].id, "doctor_id": card[0].id, "appointment_date": last_week, "start_time": "11:00", "end_time": "11:30", "reason": "Heart palpitations",             "status": "cancelled"},
            {"patient_id": patients[3].id, "doctor_id": paed[1].id, "appointment_date": last_week, "start_time": "09:30", "end_time": "10:00", "reason": "Fever consultation",             "status": "cancelled"},
            {"patient_id": patients[6].id, "doctor_id": derm[3].id,  "appointment_date": two_weeks, "start_time": "10:00", "end_time": "10:30", "reason": "Allergy test",                   "status": "cancelled"},
            {"patient_id": patients[7].id, "doctor_id": orth[0].id,  "appointment_date": two_weeks, "start_time": "09:00", "end_time": "09:30", "reason": "Wrist sprain",                   "status": "cancelled"},
        ]

        appt_objs = [Appointment(**a) for a in appts]
        db.add_all(appt_objs)
        db.commit()

        # ── Reviews on completed visits + one leave day ───
        print("[R] Reviews …")
        review_text = [
            (5, "Very thorough and explained everything clearly."),
            (5, "Quick appointment, no waiting. Highly recommend."),
            (4, "Good advice, felt comfortable throughout."),
            (5, "Friendly and patient with my child."),
            (4, "Recovery plan was easy to follow."),
            (5, "Clear test results explanation, very reassuring."),
        ]
        # John Doe's visit (first completed) is left unrated so the demo shows "Rate visit"
        done = [a for a in appt_objs if a.status == "completed"][1:]
        for a, (stars, text) in zip(done, review_text):
            db.add(Review(appointment_id=a.id, patient_id=a.patient_id, doctor_id=a.doctor_id, rating=stars, comment=text))
        db.add(DoctorLeave(doctor_id=card[1].id, leave_date=next_wd(2), reason="Cardiology conference"))
        db.commit()

        print("")
        print("[OK] Seed done!")
        print("=" * 62)
        print("  Admin  : admin@medicare.com          / Admin@123")
        print("  Doctor : heart.sarah@clinic.com      / Doctor@123  (any of 20)")
        print("  Patient: john.doe@example.com         / Patient@123 (any of 8)")
        print("=" * 62)
        print("  Doctors: %d  Patients: %d  Appointments: %d" % (len(doctors), len(patients), len(appts)))
        print("--> python -m uvicorn app.main:app --reload")

    except Exception as e:
        db.rollback()
        import traceback; traceback.print_exc()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()