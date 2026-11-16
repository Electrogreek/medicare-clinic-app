# 🩺 MediCare Clinic

**A full-stack clinic appointment platform** — patients book doctors online, doctors run a live queue and write digital prescriptions, and admins manage the clinic from an analytics dashboard.

🔗 **Live demo:** https://medicare-clinic-y4c7.onrender.com

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-4169E1?logo=postgresql&logoColor=white)
![Tests](https://img.shields.io/badge/tests-120%20passing-brightgreen)
![Deploy](https://img.shields.io/badge/deployed%20on-Render-46E3B7?logo=render&logoColor=white)

---

## 🔑 Try it (demo accounts)

| Role | Email | Password |
|---|---|---|
| 🩺 Doctor | `heart.sarah@clinic.com` | `Doctor@123` |
| 🧑 Patient | `john.doe@example.com` | `Patient@123` |

Or click **Sign up** to create your own patient account — you're signed in straight away and taken to booking.

> The admin account is private on the live site. Demo accounts are shared, so data may change as visitors try things.

---

## ✨ Features

### Public website
- Landing page with live clinic stats, specialties and FAQ
- **Doctor directory** — search, filter by specialty, ratings, fees, experience and **real "next available" slot**
- Patient reviews pulled from verified, completed visits
- Contact form (spam-protected) that lands in the admin inbox

### 🧑 Patient
- 3-step booking: choose doctor → pick from 14-day date chips → morning / afternoon / evening slots
- Reschedule, cancel, **add to calendar** (.ics)
- Digital prescriptions (view & print) and full **medical history timeline**
- Rate completed visits (1–5 ★)
- Profile with blood group, BMI scale, allergies, emergency contact
- Dashboard charts: visits per month, care by specialty, health snapshot
- In-app notifications

### 🩺 Doctor
- **Today's queue:** check in → start consultation → notes / Rx → done
- Mark today's or past visits completed
- Leave days on an interactive calendar (blocks booking automatically)
- Reviews page with rating distribution
- Profile: bio, qualifications, experience, languages, fee
- Charts: monthly appointments, status split, busiest weekdays

### 🛠️ Admin
- Analytics dashboard: KPIs, 6-month trend, status & specialty donuts, peak hours, top doctors, patient demographics
- Doctors (card / table view), patients and appointments management
- Reception check-in, CSV export, global search
- Website enquiries inbox, notifications for every booking and completed visit

---

## 🧱 Tech stack

| Layer | Technology |
|---|---|
| Backend | **FastAPI**, SQLAlchemy 2, Pydantic v2 |
| Database | **PostgreSQL** (Neon) in production · SQLite locally |
| Auth | JWT (python-jose) + bcrypt password hashing, role-based access |
| Frontend | Jinja2 templates, vanilla JavaScript, hand-built SVG charts (no chart library) |
| Testing | pytest (120 tests) |
| Hosting | Render (web) + Neon (Postgres), Singapore region |

---

## 🔒 Security highlights
- Role-based access checked **on the server** for every request (patients see only their data; doctors only their own patients)
- Passwords hashed with bcrypt; admin password set via environment variable in production
- App refuses to start in production with a default JWT secret or weak admin password
- All user text escaped before rendering (XSS-safe); CSV export guarded against formula injection
- Input validation on every API with Pydantic

---

## 🚀 Run locally

**Requirements:** Python 3.11+

```bash
git clone https://github.com/Electrogreek/medicare-clinic-app.git
cd medicare-clinic-app

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
```

Set these in `.env` for local use:

```
DATABASE_URL=sqlite:///./medicare.db
APP_ENV=local
SEED_DEMO_DATA=true
```

Start the app:

```bash
python -m uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000** — demo data loads automatically on first run.
Locally the login page also shows an **Admin** demo button (`admin@medicare.com` / `Admin@123`).

API docs: **http://127.0.0.1:8000/docs**

### Run tests

```bash
python -m pytest -q
```

---

## ⚙️ Environment variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Database connection (SQLite locally, Postgres in production) |
| `JWT_SECRET_KEY` | Secret for signing login tokens (required in production) |
| `APP_ENV` | `local` or `production` |
| `SEED_DEMO_DATA` | `true` loads demo doctors/patients into an **empty** database |
| `ADMIN_PASSWORD` | Private admin password (required in production, 10+ characters) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Login session length |

---

## ☁️ Deployment

Deployed with a **Render Blueprint** (`render.yaml`):

1. Create a free Postgres database on **Neon** and copy the pooled connection string
2. On **Render**: New → Blueprint → select this repo
3. Fill in `DATABASE_URL` and `ADMIN_PASSWORD` → Deploy

Every push to `main` redeploys automatically.

---

## 📁 Project structure

```
app/
  core/          # business rules, security, error handling
  models/        # SQLAlchemy models
  routers/       # API + page routes (auth, appointments, queue, insights, …)
  schemas/       # Pydantic request/response models
  services/      # booking logic, notifications, demo profiles
  templates/     # Jinja2 pages (landing, auth, admin, doctor, patient)
static/
  css/  js/  img/
tests/           # pytest suite
render.yaml      # Render deployment blueprint
seed.py          # demo data
```

---

## 👤 Author

**Nehal Shaikh** — [GitHub @Electrogreek](https://github.com/Electrogreek)
