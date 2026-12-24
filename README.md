# SmartCampus – Student Monitoring & Grievance Management System

An accessible, multilingual **Smart Student Monitoring & Grievance Management System** built with **FastAPI**, **SQLite**, **Scikit-learn (Joblib)**, **HTML**, **CSS**, and **JavaScript**.

It features a dark navy-blue institutional monitoring layout with a left-side **Student Grievance Kiosk** (voice input, manual typing, camera/photo upload in English, Kannada, and Hindi) and a right-side **Student Department Monitoring & Resolution Pipeline** with live KPIs, horizontal department bar chart, department filters, search, and instant stage updates.

---

## Project Folder Structure

```text
Sneha Project/
├── backend/
│   ├── __init__.py
│   ├── main.py              # Existing grievance app plus academic router mounting
│   ├── academic.py          # Role-based auth, academic APIs, uploads and analytics
│   ├── database.py          # SQLite schema, parameterized grievance queries, migrations
│   ├── ml_service.py        # Language detection + Joblib ML inference & unit routing
│   └── train_models.py      # Trains Department & Urgency Scikit-learn classifiers
├── frontend/
│   ├── index.html           # SmartCampus dashboard layout
│   ├── styles.css           # Institutional navy-blue & card-based responsive styling
│   └── app.js               # Voice input, camera upload, live API integration & charts
├── models/
│   ├── department_model.joblib   # Trained Department classification model
│   └── urgency_model.joblib      # Trained Urgency classification model
├── uploads/
│   ├── evidence/            # Complaint evidence photos
│   ├── assignments/         # Assignment instructions
│   ├── submissions/         # Student submission files
│   ├── notes/               # Study note files
│   └── question_papers/     # PYQ PDFs
├── data/
│   └── smartcampus.db       # SQLite database (auto-created & seeded on first run)
├── requirements.txt
└── README.md
```

---

## Features

- **Multilingual Grievance Kiosk:** Supports **English**, **Kannada (ಕನ್ನಡ)**, and **Hindi (हिंदी)** with automatic Unicode script language detection.
- **Multiple Input Methods:**
  - **Tap to Speak:** Web Speech API voice capture mapped to `en-IN`, `kn-IN`, or `hi-IN`.
  - **Write / Type:** Manual entry with character counter and validation.
  - **Camera Upload:** Image evidence upload (up to 5 MB) with live thumbnail preview and table lightbox viewer.
- **Two Trained ML Models (Scikit-learn + Joblib):**
  - **Department Classification Model:** Routes complaints to *Academics, Examination, Administration, Hostel, Library, Accounts & Fees,* or *Placement & Training*.
  - **Urgency Classification Model:** Predicts urgency level (*High, Medium, Low*).
- **Live Monitoring Dashboard:**
  - Four dynamic KPI cards: *Total Complaints, In Progress / Assigned, High Urgency Active, Solved Tickets*.
  - Horizontal bar chart: **Live Complaints by Student Department** (click a bar to filter).
  - Department filter pills, search box, and workflow stage filter.
  - **Resolution Workflow:** `Open → Assigned to Department → In Progress → Solved` with instant SQLite persistence and timestamp updates.

---

## REST API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service health check and model status |
| `POST` | `/api/complaints` | Submit a complaint (JSON or `multipart/form-data` with photo evidence) |
| `GET` | `/api/complaints` | Retrieve complaints, live KPI stats, and department counts (supports `?department=`, `?status=`, `?search=`) |
| `PATCH` | `/api/complaints/{ticket_id}/status` | Update status by ticket number (e.g., `STU-2001`) or numeric ID |
| `DELETE` | `/api/complaints/clear` | Delete all complaint records and uploaded evidence photos |
| `POST` | `/api/complaints/seed` | Restore the default sample student complaint records |

### Academic APIs

Academic tables are added by idempotent `CREATE TABLE IF NOT EXISTS` operations during the existing database initialization. The existing `complaints` table and its rows are preserved.

| Method | Endpoint | Access / purpose |
|---|---|---|
| `POST` | `/api/register` | Public student self-registration |
| `POST` | `/api/login` | Sign in and receive a bearer access token |
| `GET` | `/api/profile` | Current authenticated profile |
| `GET`, `POST` | `/api/users` | Admin account management |
| `PATCH` | `/api/users/{id}/active` | Admin activate/deactivate account |
| `GET`, `POST`, `DELETE` | `/api/subjects` | List/create/delete subjects (writes admin-only) |
| `GET`, `POST`, `DELETE` | `/api/assignments` | List/publish assignments; delete at `/api/assignments/{id}` |
| `GET` | `/api/assignments/{id}` | Read an assignment |
| `POST`, `GET` | `/api/submissions` | Student submit; list scoped submissions |
| `PATCH` | `/api/submissions/{id}/evaluate` | Faculty/admin marks and feedback |
| `POST`, `GET`, `PATCH`, `DELETE` | `/api/notes` | Upload/list/edit/delete notes (edit/delete at `/api/notes/{id}`) |
| `POST`, `GET`, `PATCH`, `DELETE` | `/api/question-papers` | Upload/list/edit/delete PYQs (item routes use `/{id}`) |
| `POST`, `GET` | `/api/attendance` | Mark and list attendance |
| `GET` | `/api/attendance/summary` | Subject-wise attendance percentages and under-75% flags |
| `POST`, `GET` | `/api/marks` | Enter and view subject assessment marks |
| `GET` | `/api/performance` | Scoped marks averages and assignment completion |
| `GET` | `/api/academic/dashboard` | Role-scoped academic statistics and chart data |
| `GET` | `/api/files/{kind}/{id}` | Authenticated, role-checked academic file download |

Academic endpoints require `Authorization: Bearer <access_token>` except student registration and login. Students can self-register; faculty/admin accounts are created by an administrator. Uploaded documents are limited to 20 MB, assigned unique filenames, checked against permitted extensions and basic file signatures, and stored on disk rather than in SQLite.

For local admin bootstrap, set secrets before starting the server (PowerShell):

```powershell
$env:SMARTCAMPUS_SECRET_KEY = "replace-with-a-long-random-secret"
$env:SMARTCAMPUS_ADMIN_EMAIL = "admin@smartcampus.edu.in"
$env:SMARTCAMPUS_ADMIN_PASSWORD = "replace-with-a-strong-password"
```

On startup, the app creates the initial admin only when both admin values are configured and that email does not already exist. Keep these values out of source control. Existing student grievance submission remains available without academic sign-in for backward compatibility.

---

## Setup & Run Instructions (Windows PowerShell)

### 1. Create and Activate Virtual Environment (if not already created)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies

```powershell
python -m pip install -r requirements.txt
```

### 3. Train the ML Models

```powershell
python -m backend.train_models
```

*(Note: Models are also automatically trained on startup if missing from `models/`.)*

### 4. Start the FastAPI Server

```powershell
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

### 5. Open the Application

- **Dashboard UI:** http://127.0.0.1:8000
- **Interactive API Docs (Swagger):** http://127.0.0.1:8000/docs

---

## SQLite Database Schema

The pre-existing `complaints` table is unchanged. Academic migrations add `users`, `students`, `faculty`, `subjects`, `assignments`, `submissions`, `notes`, `question_papers`, `attendance`, and `marks`. They use foreign keys, unique constraints, role/status checks, and query indexes; uploaded file paths are stored in the academic tables.

The original `complaints` table retains these columns:

| Column | Type | Description |
|---|---|---|
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT` | Internal row ID |
| `ticket_no` | `TEXT UNIQUE NOT NULL` | Unique ticket ID (e.g., `STU-2001`) |
| `student_name` | `TEXT` | Optional student name |
| `student_id` | `TEXT` | Optional student ID / USN |
| `complaint` | `TEXT NOT NULL` | Complaint description |
| `language` | `TEXT NOT NULL` | Detected language (`English`, `Kannada`, `Hindi`) |
| `department` | `TEXT NOT NULL` | ML-predicted department |
| `urgency` | `TEXT NOT NULL` | ML-predicted urgency (`High`, `Medium`, `Low`) |
| `status` | `TEXT NOT NULL` | Workflow stage (`Open`, `Assigned to Department`, `In Progress`, `Solved`) |
| `assigned_unit` | `TEXT NOT NULL` | Specific campus unit assigned inside the department |
| `updated_at` | `TEXT NOT NULL` | Latest update date & time (`YYYY-MM-DD HH:MM:SS`) |
| `evidence_image` | `TEXT` | Relative URL to uploaded evidence photo (`/uploads/...`) |

All database operations use parameterized SQL queries to prevent SQL injection.
