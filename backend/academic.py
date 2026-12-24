"""Role-protected academic APIs mounted into the existing SmartCampus app."""

from datetime import date, datetime, timedelta
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.database import get_connection, get_timestamp

router = APIRouter(prefix="/api", tags=["academic"])
bearer = HTTPBearer(auto_error=False)
UPLOAD_ROOT = Path(__file__).resolve().parent.parent / "uploads"
TOKEN_TTL_SECONDS = 12 * 60 * 60
UPLOAD_LIMIT = 20 * 1024 * 1024
ALLOWED_FILES = {
    "assignments": {".pdf", ".doc", ".docx", ".zip"},
    "submissions": {".pdf", ".doc", ".docx", ".zip"},
    "notes": {".pdf", ".doc"},
    "question_papers": {".pdf"},
}


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=200)
    full_name: str = Field(min_length=2, max_length=120)
    student_number: str = Field(min_length=2, max_length=40)
    department: str = Field(min_length=2, max_length=100)
    semester: int = Field(ge=1, le=12)


class LoginRequest(BaseModel):
    email: str
    password: str


class AccountRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=200)
    full_name: str = Field(min_length=2, max_length=120)
    role: str
    student_number: Optional[str] = Field(default=None, max_length=40)
    department: str = Field(min_length=2, max_length=100)
    semester: Optional[int] = Field(default=None, ge=1, le=12)


class EvaluateRequest(BaseModel):
    marks: float = Field(ge=0, le=100)
    feedback: str = Field(default="", max_length=4000)


class AttendanceRequest(BaseModel):
    student_number: str = Field(min_length=2, max_length=40)
    subject_id: int = Field(gt=0)
    attendance_date: date
    status: str


class MarksRequest(BaseModel):
    student_number: str = Field(min_length=2, max_length=40)
    subject_id: int = Field(gt=0)
    assessment_name: str = Field(min_length=1, max_length=120)
    score: float = Field(ge=0)
    max_score: float = Field(gt=0)


class SubjectRequest(BaseModel):
    code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=2, max_length=120)
    department: str = Field(min_length=2, max_length=100)
    semester: int = Field(ge=1, le=12)
    faculty_id: Optional[int] = Field(default=None, gt=0)


class NoteUpdateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=5000)


class QuestionPaperUpdateRequest(BaseModel):
    subject_name: str = Field(min_length=2, max_length=120)
    exam_year: int = Field(ge=1950, le=2200)
    exam_type: str


def set_upload_root(path: Path) -> None:
    global UPLOAD_ROOT
    UPLOAD_ROOT = path.resolve()
    for folder in (*ALLOWED_FILES, "evidence"):
        (UPLOAD_ROOT / folder).mkdir(parents=True, exist_ok=True)


def _secret() -> bytes:
    return os.environ.get("SMARTCAMPUS_SECRET_KEY", "").encode("utf-8") or _process_secret


_process_secret = secrets.token_bytes(32)


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(digest).decode()}"


def _password_matches(password: str, stored: str) -> bool:
    try:
        algorithm, salt_text, digest_text = stored.split("$", 2)
        if algorithm != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode())
        expected = base64.urlsafe_b64decode(digest_text.encode())
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _issue_token(user_id: int, role: str) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": user_id, "role": role, "exp": int(datetime.utcnow().timestamp()) + TOKEN_TTL_SECONDS}).encode()
    ).decode().rstrip("=")
    signature = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def _decode_token(token: str) -> dict:
    try:
        payload, signature = token.split(".", 1)
        expected = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError
        decoded = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        claims = json.loads(decoded)
        if int(claims["exp"]) < int(datetime.utcnow().timestamp()):
            raise ValueError
        return claims
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=401, detail="Invalid or expired access token.")


def current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> dict:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Sign in to access this resource.")
    claims = _decode_token(credentials.credentials)
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, email, role, full_name, student_number, department, semester, active FROM users WHERE id = ?",
            (claims["sub"],),
        ).fetchone()
    finally:
        conn.close()
    if not row or not row["active"] or row["role"] != claims["role"]:
        raise HTTPException(status_code=401, detail="This account is unavailable.")
    return dict(row)


def require_roles(*roles: str):
    def check(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Your account role cannot perform this action.")
        return user
    return check


def _profile_id(conn: sqlite3.Connection, user: dict, role: str) -> Optional[int]:
    table = "students" if role == "student" else "faculty"
    row = conn.execute(f"SELECT id FROM {table} WHERE user_id = ?", (user["id"],)).fetchone()
    return row["id"] if row else None


def _create_account(conn: sqlite3.Connection, data: dict) -> int:
    role = data["role"]
    if role not in {"admin", "faculty", "student"}:
        raise HTTPException(status_code=422, detail="Role must be admin, faculty, or student.")
    if role == "student" and (not data.get("student_number") or not data.get("semester")):
        raise HTTPException(status_code=422, detail="Student accounts require student number and semester.")
    cursor = conn.execute(
        "INSERT INTO users(email, password_hash, role, full_name, student_number, department, semester, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (data["email"].strip().lower(), _hash_password(data["password"]), role, data["full_name"].strip(),
         (data.get("student_number") or "").strip() or None, data["department"].strip(), data.get("semester"), get_timestamp()),
    )
    user_id = cursor.lastrowid
    if role == "student":
        conn.execute(
            "INSERT INTO students(user_id, student_number, department, semester, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, data["student_number"].strip(), data["department"].strip(), data["semester"], get_timestamp()),
        )
    elif role == "faculty":
        conn.execute(
            "INSERT INTO faculty(user_id, department, created_at) VALUES (?, ?, ?)",
            (user_id, data["department"].strip(), get_timestamp()),
        )
    return user_id


def bootstrap_admin() -> None:
    email = os.environ.get("SMARTCAMPUS_ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("SMARTCAMPUS_ADMIN_PASSWORD", "")
    if not email or len(password) < 10:
        return
    conn = get_connection()
    try:
        exists = conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone()
        if not exists:
            _create_account(conn, {"email": email, "password": password, "full_name": "Campus Administrator", "role": "admin", "department": "Administration"})
            conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
    finally:
        conn.close()


def _store_file(upload: UploadFile, category: str) -> str:
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in ALLOWED_FILES[category]:
        allowed = ", ".join(sorted(ALLOWED_FILES[category]))
        raise HTTPException(status_code=400, detail=f"Unsupported file type. Allowed: {allowed}.")
    content = upload.file.read(UPLOAD_LIMIT + 1)
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > UPLOAD_LIMIT:
        raise HTTPException(status_code=413, detail="File exceeds the 20 MB upload limit.")
    signatures = {
        ".pdf": content.startswith(b"%PDF-"),
        ".zip": content.startswith(b"PK\x03\x04"),
        ".docx": content.startswith(b"PK\x03\x04"),
        ".doc": content.startswith(bytes.fromhex("D0CF11E0A1B11AE1")),
    }
    if suffix in signatures and not signatures[suffix]:
        raise HTTPException(status_code=400, detail="File contents do not match the selected document type.")
    folder = UPLOAD_ROOT / category
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{suffix}"
    (folder / name).write_bytes(content)
    return f"{category}/{name}"


def _delete_file(path: Optional[str]) -> None:
    if not path:
        return
    target = (UPLOAD_ROOT / path).resolve()
    try:
        target.relative_to(UPLOAD_ROOT.resolve())
    except ValueError:
        return
    if target.is_file():
        target.unlink(missing_ok=True)


def _file_link(path: str) -> str:
    return "/api/files/" + path


def _faculty_for_write(conn: sqlite3.Connection, user: dict, faculty_id: Optional[int] = None) -> int:
    if user["role"] == "faculty":
        faculty_id = _profile_id(conn, user, "faculty")
    row = conn.execute("SELECT id FROM faculty WHERE id = ?", (faculty_id,)).fetchone() if faculty_id else None
    if not row:
        raise HTTPException(status_code=422, detail="Choose an active faculty account for this resource.")
    return row["id"]


def _subject_access(conn: sqlite3.Connection, subject_id: int, user: dict) -> sqlite3.Row:
    subject = conn.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found.")
    if user["role"] == "faculty":
        faculty_id = _profile_id(conn, user, "faculty")
        if subject["faculty_id"] not in (None, faculty_id):
            raise HTTPException(status_code=403, detail="This subject is assigned to another faculty member.")
    return subject


@router.post("/register", status_code=201)
def register(payload: RegisterRequest):
    conn = get_connection()
    try:
        user_id = _create_account(conn, {**payload.model_dump(), "role": "student"})
        conn.commit()
        return {"message": "Student account created.", "user_id": user_id}
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Email or student number is already registered.")
    finally:
        conn.close()


@router.post("/login")
def login(payload: LoginRequest):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (payload.email.strip().lower(),)).fetchone()
    finally:
        conn.close()
    if not row or not row["active"] or not _password_matches(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    user = {key: row[key] for key in ("id", "email", "role", "full_name", "student_number", "department", "semester")}
    return {"access_token": _issue_token(row["id"], row["role"]), "token_type": "bearer", "user": user}


@router.get("/profile")
def profile(user: dict = Depends(current_user)):
    return {"user": user}


@router.get("/users")
def list_users(user: dict = Depends(require_roles("admin"))):
    conn = get_connection()
    try:
        rows = conn.execute("""SELECT u.id, u.email, u.role, u.full_name, u.student_number, u.department, u.semester, u.active, u.created_at,
            f.id AS faculty_id, s.id AS student_id FROM users u
            LEFT JOIN faculty f ON f.user_id=u.id LEFT JOIN students s ON s.user_id=u.id
            ORDER BY u.role, u.full_name""").fetchall()
        return {"users": [dict(row) for row in rows]}
    finally:
        conn.close()


@router.post("/users", status_code=201)
def create_user(payload: AccountRequest, user: dict = Depends(require_roles("admin"))):
    conn = get_connection()
    try:
        user_id = _create_account(conn, payload.model_dump())
        conn.commit()
        return {"user_id": user_id, "message": "Account created."}
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Email or student number is already in use.")
    finally:
        conn.close()


@router.patch("/users/{user_id}/active")
def set_user_active(user_id: int, active: bool = Query(...), user: dict = Depends(require_roles("admin"))):
    conn = get_connection()
    try:
        cursor = conn.execute("UPDATE users SET active = ? WHERE id = ? AND role != 'admin'", (int(active), user_id))
        conn.commit()
        if not cursor.rowcount:
            raise HTTPException(status_code=404, detail="Account not found or cannot be deactivated.")
        return {"message": "Account status updated."}
    finally:
        conn.close()


@router.get("/subjects")
def list_subjects(user: dict = Depends(current_user)):
    conn = get_connection()
    try:
        query = "SELECT s.*, u.full_name AS faculty_name FROM subjects s LEFT JOIN faculty f ON f.id=s.faculty_id LEFT JOIN users u ON u.id=f.user_id"
        params = ()
        if user["role"] == "student":
            query += " WHERE s.semester = ? AND s.department = ?"
            params = (user["semester"], user["department"])
        elif user["role"] == "faculty":
            query += " WHERE s.faculty_id = ? OR s.faculty_id IS NULL"
            params = (_profile_id(conn, user, "faculty"),)
        query += " ORDER BY s.semester, s.name"
        return {"subjects": [dict(row) for row in conn.execute(query, params).fetchall()]}
    finally:
        conn.close()


@router.post("/subjects", status_code=201)
def create_subject(payload: SubjectRequest, user: dict = Depends(require_roles("admin"))):
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO subjects(code,name,department,semester,faculty_id,created_at) VALUES(?,?,?,?,?,?)",
            (payload.code.strip().upper(), payload.name.strip(), payload.department.strip(), payload.semester, payload.faculty_id, get_timestamp()),
        )
        conn.commit()
        return {"id": cursor.lastrowid, "message": "Subject created."}
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Subject code already exists or faculty account is invalid.")
    finally:
        conn.close()


@router.delete("/subjects/{subject_id}")
def delete_subject(subject_id: int, user: dict = Depends(require_roles("admin"))):
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
        conn.commit()
        if not cursor.rowcount:
            raise HTTPException(status_code=404, detail="Subject not found.")
        return {"message": "Subject and linked academic records deleted."}
    finally:
        conn.close()


def _assignment_query(conn: sqlite3.Connection, user: dict, assignment_id: Optional[int] = None) -> list:
    query = """SELECT a.*, s.name AS subject_name, s.code AS subject_code, u.full_name AS faculty_name,
        sub.id AS submission_id, sub.submitted_at, sub.marks, sub.feedback,
        CASE WHEN sub.id IS NULL THEN 'Pending' WHEN sub.marks IS NOT NULL THEN 'Evaluated'
             WHEN datetime(sub.submitted_at) > datetime(a.deadline) THEN 'Late' ELSE 'Submitted' END AS submission_status
        FROM assignments a JOIN subjects s ON s.id=a.subject_id
        JOIN faculty f ON f.id=a.faculty_id JOIN users u ON u.id=f.user_id
        LEFT JOIN submissions sub ON sub.assignment_id=a.id"""
    where, params = [], []
    if user["role"] == "student":
        student = conn.execute("SELECT id FROM students WHERE user_id=?", (user["id"],)).fetchone()
        if not student:
            return []
        query = query.replace("sub.assignment_id=a.id", "sub.assignment_id=a.id AND sub.student_id=" + str(int(student["id"])))
        where += ["a.semester = ?", "s.department = ?"]
        params += [user["semester"], user["department"]]
    elif user["role"] == "faculty":
        where.append("a.faculty_id = ?")
        params.append(_profile_id(conn, user, "faculty"))
    if assignment_id is not None:
        where.append("a.id = ?")
        params.append(assignment_id)
    if where:
        query += " WHERE " + " AND ".join(where)
    query += " ORDER BY a.deadline, a.id DESC"
    return [dict(row) for row in conn.execute(query, params).fetchall()]


@router.post("/assignments", status_code=201)
def create_assignment(
    title: str = Form(..., min_length=2, max_length=180),
    description: str = Form("", max_length=5000),
    subject_id: int = Form(..., gt=0),
    semester: int = Form(..., ge=1, le=12),
    deadline: str = Form(...),
    faculty_id: Optional[int] = Form(None, gt=0),
    instructions: Optional[UploadFile] = File(None),
    user: dict = Depends(require_roles("admin", "faculty")),
):
    try:
        deadline_value = datetime.fromisoformat(deadline)
    except ValueError:
        raise HTTPException(status_code=422, detail="Deadline must be an ISO date or datetime.")
    conn = get_connection()
    path = None
    try:
        subject = _subject_access(conn, subject_id, user)
        if subject["semester"] != semester:
            raise HTTPException(status_code=422, detail="Assignment semester must match the subject semester.")
        owner = _faculty_for_write(conn, user, faculty_id)
        if instructions and instructions.filename:
            path = _store_file(instructions, "assignments")
        cursor = conn.execute(
            "INSERT INTO assignments(title,description,subject_id,semester,deadline,instructions_path,faculty_id,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (title.strip(), description.strip(), subject_id, semester, deadline_value.isoformat(timespec="minutes"), path, owner, get_timestamp()),
        )
        conn.commit()
        return {"id": cursor.lastrowid, "message": "Assignment published."}
    except sqlite3.IntegrityError:
        conn.rollback()
        _delete_file(path)
        raise HTTPException(status_code=422, detail="Invalid subject or faculty account.")
    finally:
        conn.close()


@router.get("/assignments")
def list_assignments(user: dict = Depends(current_user)):
    conn = get_connection()
    try:
        assignments = _assignment_query(conn, user)
        for item in assignments:
            item["instructions_url"] = f"/api/files/assignment/{item['id']}" if item["instructions_path"] else None
        return {"assignments": assignments}
    finally:
        conn.close()


@router.get("/assignments/{assignment_id}")
def get_assignment(assignment_id: int, user: dict = Depends(current_user)):
    conn = get_connection()
    try:
        rows = _assignment_query(conn, user, assignment_id)
        if not rows:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        item = rows[0]
        item["instructions_url"] = f"/api/files/assignment/{item['id']}" if item["instructions_path"] else None
        return item
    finally:
        conn.close()


@router.delete("/assignments/{assignment_id}")
def delete_assignment(assignment_id: int, user: dict = Depends(require_roles("admin", "faculty"))):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM assignments WHERE id=?", (assignment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        if user["role"] == "faculty" and row["faculty_id"] != _profile_id(conn, user, "faculty"):
            raise HTTPException(status_code=403, detail="You can only delete your own assignments.")
        paths = [row["instructions_path"]]
        paths.extend(r[0] for r in conn.execute("SELECT file_path FROM submissions WHERE assignment_id=?", (assignment_id,)))
        conn.execute("DELETE FROM assignments WHERE id=?", (assignment_id,))
        conn.commit()
        for path in paths:
            _delete_file(path)
        return {"message": "Assignment and submissions deleted."}
    finally:
        conn.close()


@router.post("/submissions", status_code=201)
def create_submission(assignment_id: int = Form(..., gt=0), file: UploadFile = File(...), user: dict = Depends(require_roles("student"))):
    conn = get_connection()
    path = None
    try:
        student_id = _profile_id(conn, user, "student")
        assignment = conn.execute("SELECT * FROM assignments WHERE id=?", (assignment_id,)).fetchone()
        if not student_id or not assignment or assignment["semester"] != user["semester"]:
            raise HTTPException(status_code=404, detail="Assignment not found for this student.")
        subject = conn.execute("SELECT department FROM subjects WHERE id=?", (assignment["subject_id"],)).fetchone()
        if not subject or subject["department"] != user["department"]:
            raise HTTPException(status_code=404, detail="Assignment not found for this student.")
        path = _store_file(file, "submissions")
        previous = conn.execute("SELECT file_path FROM submissions WHERE assignment_id=? AND student_id=?", (assignment_id, student_id)).fetchone()
        submitted_at = get_timestamp()
        conn.execute(
            "INSERT INTO submissions(assignment_id,student_id,file_path,submitted_at) VALUES(?,?,?,?) ON CONFLICT(assignment_id,student_id) DO UPDATE SET file_path=excluded.file_path, submitted_at=excluded.submitted_at, marks=NULL, feedback='', evaluated_at=NULL",
            (assignment_id, student_id, path, submitted_at),
        )
        conn.commit()
        if previous:
            _delete_file(previous["file_path"])
        status = "Late" if datetime.fromisoformat(submitted_at) > datetime.fromisoformat(assignment["deadline"]) else "Submitted"
        return {"message": "Assignment submitted.", "status": status, "submitted_at": submitted_at}
    except sqlite3.IntegrityError:
        conn.rollback()
        _delete_file(path)
        raise HTTPException(status_code=422, detail="Submission could not be saved.")
    finally:
        conn.close()


@router.get("/submissions")
def list_submissions(assignment_id: Optional[int] = Query(None, gt=0), user: dict = Depends(current_user)):
    query = """SELECT sub.*, a.title AS assignment_title, a.deadline, s.name AS subject_name,
        st.student_number, stu.full_name AS student_name, f.user_id AS faculty_user_id,
        CASE WHEN sub.marks IS NOT NULL THEN 'Evaluated' WHEN datetime(sub.submitted_at) > datetime(a.deadline) THEN 'Late' ELSE 'Submitted' END AS status
        FROM submissions sub JOIN assignments a ON a.id=sub.assignment_id
        JOIN subjects s ON s.id=a.subject_id JOIN students st ON st.id=sub.student_id
        JOIN users stu ON stu.id=st.user_id JOIN faculty f ON f.id=a.faculty_id"""
    clauses, params = [], []
    conn = get_connection()
    try:
        if user["role"] == "student":
            clauses.append("sub.student_id=?")
            params.append(_profile_id(conn, user, "student"))
        elif user["role"] == "faculty":
            clauses.append("a.faculty_id=?")
            params.append(_profile_id(conn, user, "faculty"))
        if assignment_id:
            clauses.append("a.id=?")
            params.append(assignment_id)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY sub.submitted_at DESC"
        rows = [dict(row) for row in conn.execute(query, params).fetchall()]
        for row in rows:
            row["download_url"] = f"/api/files/submission/{row['id']}"
        return {"submissions": rows}
    finally:
        conn.close()


@router.patch("/submissions/{submission_id}/evaluate")
def evaluate_submission(submission_id: int, payload: EvaluateRequest, user: dict = Depends(require_roles("admin", "faculty"))):
    conn = get_connection()
    try:
        row = conn.execute("SELECT sub.id, a.faculty_id FROM submissions sub JOIN assignments a ON a.id=sub.assignment_id WHERE sub.id=?", (submission_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Submission not found.")
        if user["role"] == "faculty" and row["faculty_id"] != _profile_id(conn, user, "faculty"):
            raise HTTPException(status_code=403, detail="You can only evaluate your own assignments.")
        conn.execute("UPDATE submissions SET marks=?, feedback=?, evaluated_at=? WHERE id=?", (payload.marks, payload.feedback.strip(), get_timestamp(), submission_id))
        conn.commit()
        return {"message": "Submission evaluated."}
    finally:
        conn.close()


@router.post("/notes", status_code=201)
def create_note(
    title: str = Form(..., min_length=2, max_length=180), description: str = Form("", max_length=5000),
    subject_id: int = Form(..., gt=0), semester: int = Form(..., ge=1, le=12), unit: int = Form(..., gt=0),
    faculty_id: Optional[int] = Form(None, gt=0), file: UploadFile = File(...),
    user: dict = Depends(require_roles("admin", "faculty")),
):
    conn = get_connection()
    path = None
    try:
        subject = _subject_access(conn, subject_id, user)
        if subject["semester"] != semester:
            raise HTTPException(status_code=422, detail="Notes semester must match the subject semester.")
        owner = _faculty_for_write(conn, user, faculty_id)
        path = _store_file(file, "notes")
        cursor = conn.execute("INSERT INTO notes(title,description,subject_id,semester,unit,file_path,faculty_id,created_at) VALUES(?,?,?,?,?,?,?,?)", (title.strip(), description.strip(), subject_id, semester, unit, path, owner, get_timestamp()))
        conn.commit()
        return {"id": cursor.lastrowid, "message": "Study notes uploaded."}
    except sqlite3.IntegrityError:
        conn.rollback()
        _delete_file(path)
        raise HTTPException(status_code=422, detail="Invalid subject or faculty account.")
    finally:
        conn.close()


@router.get("/notes")
def list_notes(subject: Optional[str] = None, semester: Optional[int] = Query(None, ge=1, le=12), unit: Optional[int] = Query(None, gt=0), user: dict = Depends(current_user)):
    query = "SELECT n.*, s.name AS subject_name, s.code AS subject_code, u.full_name AS faculty_name FROM notes n JOIN subjects s ON s.id=n.subject_id JOIN faculty f ON f.id=n.faculty_id JOIN users u ON u.id=f.user_id"
    clauses, params = [], []
    if user["role"] == "student":
        clauses.extend(["n.semester=?", "s.department=?"])
        params.extend([user["semester"], user["department"]])
    elif user["role"] == "faculty":
        clauses.append("n.faculty_id=?")
        profile_conn = get_connection()
        try:
            params.append(_profile_id(profile_conn, user, "faculty"))
        finally:
            profile_conn.close()
    if subject:
        clauses.append("(s.name LIKE ? OR s.code LIKE ?)")
        params.extend([f"%{subject.strip()}%"] * 2)
    if semester:
        clauses.append("n.semester=?")
        params.append(semester)
    if unit:
        clauses.append("n.unit=?")
        params.append(unit)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY n.created_at DESC"
    conn = get_connection()
    try:
        rows = [dict(row) for row in conn.execute(query, params).fetchall()]
        for row in rows:
            row["download_url"] = f"/api/files/note/{row['id']}"
        return {"notes": rows}
    finally:
        conn.close()


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, user: dict = Depends(require_roles("admin", "faculty"))):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Study note not found.")
        if user["role"] == "faculty" and row["faculty_id"] != _profile_id(conn, user, "faculty"):
            raise HTTPException(status_code=403, detail="You can only delete your own notes.")
        conn.execute("DELETE FROM notes WHERE id=?", (note_id,))
        conn.commit()
        _delete_file(row["file_path"])
        return {"message": "Study note deleted."}
    finally:
        conn.close()


@router.patch("/notes/{note_id}")
def update_note(note_id: int, payload: NoteUpdateRequest, user: dict = Depends(require_roles("admin", "faculty"))):
    conn = get_connection()
    try:
        row = conn.execute("SELECT faculty_id FROM notes WHERE id=?", (note_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Study note not found.")
        if user["role"] == "faculty" and row["faculty_id"] != _profile_id(conn, user, "faculty"):
            raise HTTPException(status_code=403, detail="You can only edit your own notes.")
        conn.execute("UPDATE notes SET title=?,description=? WHERE id=?", (payload.title.strip(), payload.description.strip(), note_id))
        conn.commit()
        return {"message": "Study note updated."}
    finally:
        conn.close()


@router.post("/question-papers", status_code=201)
def create_question_paper(
    subject_id: int = Form(..., gt=0), subject_name: str = Form(..., min_length=2, max_length=120),
    semester: int = Form(..., ge=1, le=12), exam_year: int = Form(..., ge=1950, le=2200),
    exam_type: str = Form(...), faculty_id: Optional[int] = Form(None, gt=0), file: UploadFile = File(...),
    user: dict = Depends(require_roles("admin", "faculty")),
):
    if exam_type not in {"Internal", "Midterm", "Semester End"}:
        raise HTTPException(status_code=422, detail="Exam type must be Internal, Midterm, or Semester End.")
    conn = get_connection()
    path = None
    try:
        subject = _subject_access(conn, subject_id, user)
        if subject["semester"] != semester:
            raise HTTPException(status_code=422, detail="Paper semester must match the subject semester.")
        owner = _faculty_for_write(conn, user, faculty_id)
        path = _store_file(file, "question_papers")
        cursor = conn.execute("INSERT INTO question_papers(subject_id,subject_name,semester,exam_year,exam_type,file_path,faculty_id,created_at) VALUES(?,?,?,?,?,?,?,?)", (subject_id, subject_name.strip(), semester, exam_year, exam_type, path, owner, get_timestamp()))
        conn.commit()
        return {"id": cursor.lastrowid, "message": "Question paper uploaded."}
    except sqlite3.IntegrityError:
        conn.rollback()
        _delete_file(path)
        raise HTTPException(status_code=422, detail="Invalid subject or faculty account.")
    finally:
        conn.close()


@router.get("/question-papers")
def list_question_papers(subject: Optional[str] = None, semester: Optional[int] = Query(None, ge=1, le=12), exam_year: Optional[int] = Query(None, ge=1950, le=2200), user: dict = Depends(current_user)):
    query = "SELECT q.*, u.full_name AS faculty_name FROM question_papers q JOIN faculty f ON f.id=q.faculty_id JOIN users u ON u.id=f.user_id"
    clauses, params = [], []
    if user["role"] == "student":
        clauses.extend(["q.semester=?", "EXISTS (SELECT 1 FROM subjects s WHERE s.id=q.subject_id AND s.department=?)"])
        params.extend([user["semester"], user["department"]])
    elif user["role"] == "faculty":
        clauses.append("q.faculty_id=?")
        conn = get_connection()
        try:
            params.append(_profile_id(conn, user, "faculty"))
        finally:
            conn.close()
    if subject:
        clauses.append("q.subject_name LIKE ?")
        params.append(f"%{subject.strip()}%")
    if semester:
        clauses.append("q.semester=?")
        params.append(semester)
    if exam_year:
        clauses.append("q.exam_year=?")
        params.append(exam_year)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY q.exam_year DESC, q.subject_name"
    conn = get_connection()
    try:
        rows = [dict(row) for row in conn.execute(query, params).fetchall()]
        for row in rows:
            row["download_url"] = f"/api/files/question-paper/{row['id']}"
        return {"question_papers": rows}
    finally:
        conn.close()


@router.delete("/question-papers/{paper_id}")
def delete_question_paper(paper_id: int, user: dict = Depends(require_roles("admin", "faculty"))):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM question_papers WHERE id=?", (paper_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Question paper not found.")
        if user["role"] == "faculty" and row["faculty_id"] != _profile_id(conn, user, "faculty"):
            raise HTTPException(status_code=403, detail="You can only delete your own question papers.")
        conn.execute("DELETE FROM question_papers WHERE id=?", (paper_id,))
        conn.commit()
        _delete_file(row["file_path"])
        return {"message": "Question paper deleted."}
    finally:
        conn.close()


@router.patch("/question-papers/{paper_id}")
def update_question_paper(paper_id: int, payload: QuestionPaperUpdateRequest, user: dict = Depends(require_roles("admin", "faculty"))):
    if payload.exam_type not in {"Internal", "Midterm", "Semester End"}:
        raise HTTPException(status_code=422, detail="Exam type must be Internal, Midterm, or Semester End.")
    conn = get_connection()
    try:
        row = conn.execute("SELECT faculty_id FROM question_papers WHERE id=?", (paper_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Question paper not found.")
        if user["role"] == "faculty" and row["faculty_id"] != _profile_id(conn, user, "faculty"):
            raise HTTPException(status_code=403, detail="You can only edit your own question papers.")
        conn.execute("UPDATE question_papers SET subject_name=?,exam_year=?,exam_type=? WHERE id=?", (payload.subject_name.strip(), payload.exam_year, payload.exam_type, paper_id))
        conn.commit()
        return {"message": "Question paper updated."}
    finally:
        conn.close()


@router.get("/files/{kind}/{record_id}")
def download_file(kind: str, record_id: int, user: dict = Depends(current_user)):
    allowed = {"assignment": ("assignments", "assignments", "id"), "submission": ("submissions", "submissions", "id"), "note": ("notes", "notes", "id"), "question-paper": ("question_papers", "question_papers", "id")}
    if kind not in allowed:
        raise HTTPException(status_code=404, detail="File not found.")
    table, folder, key = allowed[kind]
    conn = get_connection()
    try:
        row = conn.execute(f"SELECT * FROM {table} WHERE {key}=?", (record_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="File not found.")
        if kind == "submission":
            assignment = conn.execute("SELECT faculty_id FROM assignments WHERE id=?", (row["assignment_id"],)).fetchone()
            if user["role"] == "student" and row["student_id"] != _profile_id(conn, user, "student"):
                raise HTTPException(status_code=403, detail="You can only access your own submission.")
            if user["role"] == "faculty" and assignment["faculty_id"] != _profile_id(conn, user, "faculty"):
                raise HTTPException(status_code=403, detail="You cannot access this submission.")
            stored_path = row["file_path"]
        else:
            stored_path = row["instructions_path"] if kind == "assignment" else row["file_path"]
            if user["role"] == "student":
                student = conn.execute("SELECT department,semester FROM students WHERE user_id=?", (user["id"],)).fetchone()
                if kind == "assignment":
                    scope = conn.execute("SELECT a.semester,s.department FROM assignments a JOIN subjects s ON s.id=a.subject_id WHERE a.id=?", (record_id,)).fetchone()
                elif kind == "note":
                    scope = conn.execute("SELECT n.semester,s.department FROM notes n JOIN subjects s ON s.id=n.subject_id WHERE n.id=?", (record_id,)).fetchone()
                else:
                    scope = conn.execute("SELECT q.semester,s.department FROM question_papers q JOIN subjects s ON s.id=q.subject_id WHERE q.id=?", (record_id,)).fetchone()
                if not student or not scope or student["semester"] != scope["semester"] or student["department"] != scope["department"]:
                    raise HTTPException(status_code=404, detail="File not found.")
            if kind == "assignment" and user["role"] == "faculty" and row["faculty_id"] != _profile_id(conn, user, "faculty"):
                raise HTTPException(status_code=403, detail="You cannot access this assignment file.")
            if kind in {"note", "question-paper"} and user["role"] == "faculty" and row["faculty_id"] != _profile_id(conn, user, "faculty"):
                raise HTTPException(status_code=403, detail="You cannot access this resource.")
        target = (UPLOAD_ROOT / stored_path).resolve()
        try:
            target.relative_to(UPLOAD_ROOT.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="File not found.")
        if not target.is_file():
            raise HTTPException(status_code=404, detail="File not found.")
        return FileResponse(target, filename=target.name)
    finally:
        conn.close()


@router.post("/attendance", status_code=201)
def mark_attendance(payload: AttendanceRequest, user: dict = Depends(require_roles("admin", "faculty"))):
    if payload.status not in {"Present", "Absent"}:
        raise HTTPException(status_code=422, detail="Attendance status must be Present or Absent.")
    conn = get_connection()
    try:
        subject = _subject_access(conn, payload.subject_id, user)
        student = conn.execute("SELECT * FROM students WHERE student_number=?", (payload.student_number.strip(),)).fetchone()
        if not student or student["semester"] != subject["semester"] or student["department"] != subject["department"]:
            raise HTTPException(status_code=404, detail="Student does not belong to this subject cohort.")
        faculty_id = _faculty_for_write(conn, user)
        conn.execute("INSERT INTO attendance(student_id,subject_id,faculty_id,attendance_date,status) VALUES(?,?,?,?,?) ON CONFLICT(student_id,subject_id,attendance_date) DO UPDATE SET faculty_id=excluded.faculty_id,status=excluded.status", (student["id"], payload.subject_id, faculty_id, payload.attendance_date.isoformat(), payload.status))
        conn.commit()
        return {"message": "Attendance saved."}
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=422, detail="Invalid attendance record.")
    finally:
        conn.close()


@router.get("/attendance")
def list_attendance(subject_id: Optional[int] = Query(None, gt=0), attendance_date: Optional[date] = None, user: dict = Depends(current_user)):
    query = "SELECT a.*, st.student_number, u.full_name AS student_name, s.name AS subject_name FROM attendance a JOIN students st ON st.id=a.student_id JOIN users u ON u.id=st.user_id JOIN subjects s ON s.id=a.subject_id"
    clauses, params = [], []
    conn = get_connection()
    try:
        if user["role"] == "student":
            clauses.append("a.student_id=?")
            params.append(_profile_id(conn, user, "student"))
        elif user["role"] == "faculty":
            clauses.append("a.faculty_id=?")
            params.append(_profile_id(conn, user, "faculty"))
        if subject_id:
            clauses.append("a.subject_id=?")
            params.append(subject_id)
        if attendance_date:
            clauses.append("a.attendance_date=?")
            params.append(attendance_date.isoformat())
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY a.attendance_date DESC, u.full_name"
        return {"attendance": [dict(row) for row in conn.execute(query, params).fetchall()]}
    finally:
        conn.close()


@router.get("/attendance/summary")
def attendance_summary(subject_id: Optional[int] = Query(None, gt=0), user: dict = Depends(current_user)):
    query = """SELECT st.id AS student_id, st.student_number, u.full_name AS student_name, s.id AS subject_id, s.name AS subject_name,
        COUNT(a.id) AS classes_held, SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END) AS present,
        ROUND(100.0 * SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END) / NULLIF(COUNT(a.id),0), 1) AS percentage
        FROM students st JOIN users u ON u.id=st.user_id JOIN subjects s ON s.semester=st.semester AND s.department=st.department
        LEFT JOIN attendance a ON a.student_id=st.id AND a.subject_id=s.id"""
    clauses, params = [], []
    conn = get_connection()
    try:
        if user["role"] == "student":
            clauses.append("st.id=?")
            params.append(_profile_id(conn, user, "student"))
        if user["role"] == "faculty":
            clauses.append("(s.faculty_id=? OR s.faculty_id IS NULL)")
            params.append(_profile_id(conn, user, "faculty"))
        if subject_id:
            clauses.append("s.id=?")
            params.append(subject_id)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " GROUP BY st.id,s.id ORDER BY u.full_name,s.name"
        rows = [dict(row) for row in conn.execute(query, params).fetchall()]
        for row in rows:
            row["percentage"] = row["percentage"] or 0
            row["below_threshold"] = row["classes_held"] > 0 and row["percentage"] < 75
        return {"summary": rows}
    finally:
        conn.close()


@router.post("/marks", status_code=201)
def create_mark(payload: MarksRequest, user: dict = Depends(require_roles("admin", "faculty"))):
    if payload.score > payload.max_score:
        raise HTTPException(status_code=422, detail="Score cannot exceed maximum score.")
    conn = get_connection()
    try:
        subject = _subject_access(conn, payload.subject_id, user)
        student = conn.execute("SELECT * FROM students WHERE student_number=?", (payload.student_number.strip(),)).fetchone()
        if not student or student["semester"] != subject["semester"] or student["department"] != subject["department"]:
            raise HTTPException(status_code=404, detail="Student does not belong to this subject cohort.")
        faculty_id = _faculty_for_write(conn, user)
        conn.execute("INSERT INTO marks(student_id,subject_id,faculty_id,assessment_name,score,max_score,created_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(student_id,subject_id,assessment_name) DO UPDATE SET faculty_id=excluded.faculty_id,score=excluded.score,max_score=excluded.max_score,created_at=excluded.created_at", (student["id"], payload.subject_id, faculty_id, payload.assessment_name.strip(), payload.score, payload.max_score, get_timestamp()))
        conn.commit()
        return {"message": "Assessment marks saved."}
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=422, detail="Invalid assessment record.")
    finally:
        conn.close()


@router.get("/marks")
def list_marks(subject_id: Optional[int] = Query(None, gt=0), user: dict = Depends(current_user)):
    query = "SELECT m.*, st.student_number, stu.full_name AS student_name, s.name AS subject_name FROM marks m JOIN students st ON st.id=m.student_id JOIN users stu ON stu.id=st.user_id JOIN subjects s ON s.id=m.subject_id"
    clauses, params = [], []
    conn = get_connection()
    try:
        if user["role"] == "student":
            clauses.append("m.student_id=?")
            params.append(_profile_id(conn, user, "student"))
        elif user["role"] == "faculty":
            clauses.append("m.faculty_id=?")
            params.append(_profile_id(conn, user, "faculty"))
        if subject_id:
            clauses.append("m.subject_id=?")
            params.append(subject_id)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY stu.full_name,s.name,m.created_at DESC"
        return {"marks": [dict(row) for row in conn.execute(query, params).fetchall()]}
    finally:
        conn.close()


@router.get("/performance")
def performance(user: dict = Depends(current_user)):
    query = """SELECT st.id AS student_id, st.student_number, u.full_name AS student_name, s.id AS subject_id, s.name AS subject_name,
        (SELECT COUNT(*) FROM marks m WHERE m.student_id=st.id AND m.subject_id=s.id) AS assessment_count,
        (SELECT ROUND(AVG(100.0*m.score/m.max_score),1) FROM marks m WHERE m.student_id=st.id AND m.subject_id=s.id) AS average_percent,
        (SELECT COUNT(*) FROM assignments a WHERE a.subject_id=s.id) AS assignments,
        (SELECT COUNT(*) FROM submissions sub JOIN assignments a ON a.id=sub.assignment_id WHERE a.subject_id=s.id AND sub.student_id=st.id) AS submitted,
        (SELECT ROUND(100.0*COUNT(*)/NULLIF((SELECT COUNT(*) FROM assignments a WHERE a.subject_id=s.id),0),1)
         FROM submissions sub JOIN assignments a ON a.id=sub.assignment_id WHERE a.subject_id=s.id AND sub.student_id=st.id) AS completion_percent
        FROM students st JOIN users u ON u.id=st.user_id JOIN subjects s ON s.semester=st.semester AND s.department=st.department"""
    clauses, params = [], []
    conn = get_connection()
    try:
        if user["role"] == "student":
            clauses.append("st.id=?")
            params.append(_profile_id(conn, user, "student"))
        elif user["role"] == "faculty":
            clauses.append("(s.faculty_id=? OR s.faculty_id IS NULL)")
            params.append(_profile_id(conn, user, "faculty"))
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " GROUP BY st.id,s.id ORDER BY u.full_name,s.name"
        rows = [dict(row) for row in conn.execute(query, params).fetchall()]
        for row in rows:
            row["average_percent"] = row["average_percent"] or 0
            row["completion_percent"] = row["completion_percent"] or 0
        return {"performance": rows}
    finally:
        conn.close()


@router.get("/academic/dashboard")
def academic_dashboard(user: dict = Depends(current_user)):
    conn = get_connection()
    try:
        if user["role"] == "student":
            student_id = _profile_id(conn, user, "student")
            if not student_id:
                raise HTTPException(status_code=403, detail="Student profile is not available.")
            cohort = (user["department"], user["semester"])
            stats = {
                "total_students": 1,
                "total_faculty": conn.execute("SELECT COUNT(DISTINCT faculty_id) FROM subjects WHERE department=? AND semester=? AND faculty_id IS NOT NULL", cohort).fetchone()[0],
                "total_assignments": conn.execute("SELECT COUNT(*) FROM assignments a JOIN subjects s ON s.id=a.subject_id WHERE s.department=? AND a.semester=?", cohort).fetchone()[0],
                "pending_submissions": conn.execute("SELECT COUNT(*) FROM assignments a JOIN subjects s ON s.id=a.subject_id LEFT JOIN submissions sub ON sub.assignment_id=a.id AND sub.student_id=? WHERE s.department=? AND a.semester=? AND sub.id IS NULL", (student_id, *cohort)).fetchone()[0],
                "average_attendance": conn.execute("SELECT ROUND(100.0*SUM(status='Present')/NULLIF(COUNT(*),0),1) FROM attendance WHERE student_id=?", (student_id,)).fetchone()[0] or 0,
                "total_study_materials": conn.execute("SELECT COUNT(*) FROM notes n JOIN subjects s ON s.id=n.subject_id WHERE s.department=? AND n.semester=?", cohort).fetchone()[0],
                "total_question_papers": conn.execute("SELECT COUNT(*) FROM question_papers q JOIN subjects s ON s.id=q.subject_id WHERE s.department=? AND q.semester=?", cohort).fetchone()[0],
                "active_grievances": conn.execute("SELECT COUNT(*) FROM complaints WHERE student_id=? AND status!='Solved'", (user["student_number"],)).fetchone()[0],
            }
            distribution = [{"department": user["department"], "students": 1}]
            submission_stats = {row["status"]: row["count"] for row in conn.execute("""SELECT CASE WHEN sub.id IS NULL THEN 'Pending' WHEN sub.marks IS NOT NULL THEN 'Evaluated' WHEN datetime(sub.submitted_at)>datetime(a.deadline) THEN 'Late' ELSE 'Submitted' END AS status,COUNT(*) AS count FROM assignments a JOIN subjects s ON s.id=a.subject_id LEFT JOIN submissions sub ON sub.assignment_id=a.id AND sub.student_id=? WHERE s.department=? AND a.semester=? GROUP BY status""", (student_id, *cohort))}
            attendance = [dict(row) for row in conn.execute("SELECT s.name AS subject_name,ROUND(100.0*SUM(a.status='Present')/NULLIF(COUNT(a.id),0),1) AS percentage FROM subjects s LEFT JOIN attendance a ON a.subject_id=s.id AND a.student_id=? WHERE s.department=? AND s.semester=? GROUP BY s.id ORDER BY s.name", (student_id, *cohort))]
            academic = [dict(row) for row in conn.execute("SELECT s.name AS subject_name,ROUND(AVG(100.0*m.score/m.max_score),1) AS average_percent FROM subjects s LEFT JOIN marks m ON m.subject_id=s.id AND m.student_id=? WHERE s.department=? AND s.semester=? GROUP BY s.id ORDER BY s.name", (student_id, *cohort))]
            grievances = [dict(row) for row in conn.execute("SELECT department,COUNT(*) AS total,SUM(status!='Solved') AS active FROM complaints WHERE student_id=? GROUP BY department ORDER BY department", (user["student_number"],))]
            return {"stats": stats, "department_students": distribution, "submission_statistics": submission_stats, "attendance_overview": attendance, "academic_performance": academic, "department_grievances": grievances}

        stats = {
            "total_students": conn.execute("SELECT COUNT(*) FROM students").fetchone()[0],
            "total_faculty": conn.execute("SELECT COUNT(*) FROM faculty").fetchone()[0],
            "total_assignments": conn.execute("SELECT COUNT(*) FROM assignments").fetchone()[0],
            "pending_submissions": conn.execute("SELECT COUNT(*) FROM assignments a CROSS JOIN students st LEFT JOIN submissions sub ON sub.assignment_id=a.id AND sub.student_id=st.id WHERE sub.id IS NULL AND a.semester=st.semester").fetchone()[0],
            "average_attendance": conn.execute("SELECT ROUND(100.0*SUM(status='Present')/NULLIF(COUNT(*),0),1) FROM attendance").fetchone()[0] or 0,
            "total_study_materials": conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0],
            "total_question_papers": conn.execute("SELECT COUNT(*) FROM question_papers").fetchone()[0],
            "active_grievances": conn.execute("SELECT COUNT(*) FROM complaints WHERE status != 'Solved'").fetchone()[0],
        }
        distribution = [dict(row) for row in conn.execute("SELECT department,COUNT(*) AS students FROM students GROUP BY department ORDER BY department")]
        submission_stats = {row["status"]: row["count"] for row in conn.execute("""SELECT CASE WHEN sub.id IS NULL THEN 'Pending' WHEN sub.marks IS NOT NULL THEN 'Evaluated' WHEN datetime(sub.submitted_at) > datetime(a.deadline) THEN 'Late' ELSE 'Submitted' END AS status, COUNT(*) AS count FROM assignments a LEFT JOIN submissions sub ON sub.assignment_id=a.id GROUP BY status""")}
        attendance = [dict(row) for row in conn.execute("SELECT s.name AS subject_name,ROUND(100.0*SUM(a.status='Present')/NULLIF(COUNT(a.id),0),1) AS percentage FROM subjects s LEFT JOIN attendance a ON a.subject_id=s.id GROUP BY s.id ORDER BY s.name")]
        academic = [dict(row) for row in conn.execute("SELECT s.name AS subject_name,ROUND(AVG(100.0*m.score/m.max_score),1) AS average_percent FROM subjects s LEFT JOIN marks m ON m.subject_id=s.id GROUP BY s.id ORDER BY s.name")]
        grievances = [dict(row) for row in conn.execute("SELECT department,COUNT(*) AS total,SUM(status!='Solved') AS active FROM complaints GROUP BY department ORDER BY department")]
        if user["role"] == "faculty":
            faculty_id = _profile_id(conn, user, "faculty")
            stats["total_assignments"] = conn.execute("SELECT COUNT(*) FROM assignments WHERE faculty_id=?", (faculty_id,)).fetchone()[0]
        return {"stats": stats, "department_students": distribution, "submission_statistics": submission_stats, "attendance_overview": attendance, "academic_performance": academic, "department_grievances": grievances}
    finally:
        conn.close()