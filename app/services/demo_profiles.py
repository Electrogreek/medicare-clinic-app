"""Fill extended profiles for demo doctors/patients (only rows that don't exist yet)."""
from sqlalchemy.orm import Session

from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.profile import DoctorProfile, PatientProfile

BIOS = {
    "Cardiology": "Focuses on preventive heart care, blood pressure control and post-cardiac rehabilitation.",
    "Paediatrics": "Gentle, family-centred care for newborns, children and teens, from vaccines to growth checks.",
    "General Medicine": "First point of care for everyday illness, chronic conditions and annual health checks.",
    "Dermatology": "Treats skin, hair and nail conditions, with a special interest in eczema and acne care.",
    "Orthopedics": "Specialises in joint pain, sports injuries and recovery plans after fractures or surgery.",
}
DEGREES = {
    "Cardiology": "MBBS, MD (Medicine), DM (Cardiology)", "Paediatrics": "MBBS, MD (Paediatrics)",
    "General Medicine": "MBBS, MD (General Medicine)", "Dermatology": "MBBS, MD (Dermatology)",
    "Orthopedics": "MBBS, MS (Orthopaedics)",
}


def ensure_demo_profiles(db: Session) -> None:
    have_doc = {d for (d,) in db.query(DoctorProfile.doctor_id).all()}
    for i, d in enumerate(db.query(Doctor).order_by(Doctor.id).all()):
        if d.id in have_doc:
            continue
        db.add(DoctorProfile(
            doctor_id=d.id, bio=BIOS.get(d.specialization, ""), qualifications=DEGREES.get(d.specialization, "MBBS"),
            experience_years=[12, 8, 15, 6, 20, 10, 4, 9][i % 8], languages=["English, Hindi", "English", "English, Spanish"][i % 3],
            consultation_fee=[800, 600, 1000, 500, 1200][i % 5],
        ))
    have_pat = {p for (p,) in db.query(PatientProfile.patient_id).all()}
    for i, p in enumerate(db.query(Patient).order_by(Patient.id).limit(8).all()):
        if p.id in have_pat:
            continue
        db.add(PatientProfile(
            patient_id=p.id, blood_group=["O+", "A+", "B+", "AB+", "O-", "A-", "B-", "O+"][i % 8],
            height_cm=[175, 162, 180, 158, 172, 165, 178, 160][i % 8], weight_kg=[78, 58, 85, 52, 80, 61, 74, 64][i % 8],
            emergency_name="Family contact", emergency_phone="+447700900999",
        ))
    db.commit()