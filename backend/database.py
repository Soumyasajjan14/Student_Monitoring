"""
SQLite database layer for SmartCampus Student Monitoring & Grievance Management System.
All queries use parameterized SQL statements to prevent SQL injection.
"""

from datetime import datetime
import os
from pathlib import Path
import sqlite3
import tempfile
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
IS_VERCEL = bool(os.environ.get("VERCEL"))
DATA_DIR = (Path(tempfile.gettempdir()) / "smartcampus") if IS_VERCEL else (BASE_DIR / "data")
DB_PATH = DATA_DIR / "smartcampus.db"

DEPARTMENTS = [
    "Academics",
    "Examination",
    "Administration",
    "Hostel",
    "Library",
    "Accounts & Fees",
    "Placement & Training",
]

VALID_STATUSES = [
    "Open",
    "Assigned to Department",
    "In Progress",
    "Solved",
]

VALID_URGENCIES = ["High", "Medium", "Low"]

SEED_COMPLAINTS = [
    {
        "ticket_no": "STU-2001",
        "student_name": "Aarav Sharma",
        "student_id": "2024CS014",
        "complaint": "Classroom projector is not working in Room 204 during morning lectures.",
        "language": "English",
        "department": "Academics",
        "urgency": "Medium",
        "status": "In Progress",
        "assigned_unit": "Classroom AV & Academic Support",
        "evidence_image": None,
    },
    {
        "ticket_no": "STU-2002",
        "student_name": "Priya Nair",
        "student_id": "2023EC042",
        "complaint": "My examination results are incorrect and internal marks are missing from the marksheet.",
        "language": "English",
        "department": "Examination",
        "urgency": "High",
        "status": "Assigned to Department",
        "assigned_unit": "Results & Evaluation Cell",
        "evidence_image": None,
    },
    {
        "ticket_no": "STU-2003",
        "student_name": "Karthik Gowda",
        "student_id": "2024ME029",
        "complaint": "Hostel drinking water is not clean and smells unpleasant on the second floor.",
        "language": "English",
        "department": "Hostel",
        "urgency": "High",
        "status": "Open",
        "assigned_unit": "Hostel Warden & Sanitation Unit",
        "evidence_image": None,
    },
    {
        "ticket_no": "STU-2004",
        "student_name": "Ananya Iyer",
        "student_id": "2025IS018",
        "complaint": "Library books are unavailable for core data structures and operating systems courses.",
        "language": "English",
        "department": "Library",
        "urgency": "Medium",
        "status": "Assigned to Department",
        "assigned_unit": "Central Book Lending Desk",
        "evidence_image": None,
    },
    {
        "ticket_no": "STU-2005",
        "student_name": "Rohan Verma",
        "student_id": "2023CS088",
        "complaint": "Fee payment is deducted from my bank account but not updated on the student portal.",
        "language": "English",
        "department": "Accounts & Fees",
        "urgency": "High",
        "status": "In Progress",
        "assigned_unit": "Fee Reconciliation Counter",
        "evidence_image": None,
    },
    {
        "ticket_no": "STU-2006",
        "student_name": "Megha Kulkarni",
        "student_id": "2022CS051",
        "complaint": "Placement training sessions are not conducted regularly before upcoming campus drives.",
        "language": "English",
        "department": "Placement & Training",
        "urgency": "Medium",
        "status": "Open",
        "assigned_unit": "Training & Career Readiness Cell",
        "evidence_image": None,
    },
    {
        "ticket_no": "STU-2007",
        "student_name": "Neha Patil",
        "student_id": "2024BT009",
        "complaint": "Bonafide certificate request has been pending for three weeks at the office.",
        "language": "English",
        "department": "Administration",
        "urgency": "Medium",
        "status": "Assigned to Department",
        "assigned_unit": "Student Records & Certificates",
        "evidence_image": None,
    },
    {
        "ticket_no": "STU-2008",
        "student_name": "Siddharth Rao",
        "student_id": "2025EE031",
        "complaint": "Classroom ceiling light and fan were flickering in Seminar Hall B.",
        "language": "English",
        "department": "Academics",
        "urgency": "Low",
        "status": "Solved",
        "assigned_unit": "Classroom AV & Academic Support",
        "evidence_image": None,
    },
]


def get_timestamp() -> str:
    """Return formatted local timestamp string."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_connection() -> sqlite3.Connection:
    """Open SQLite connection with Row factory enabled."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


_db_initialized = False


def ensure_db_ready(seed_if_empty: bool = True) -> None:
    """Lazily initialize the database (important for serverless cold starts)."""
    global _db_initialized
    if not _db_initialized or not DB_PATH.exists():
        init_db(seed_if_empty=seed_if_empty)
        _db_initialized = True


def init_db(seed_if_empty: bool = True) -> None:
    """Create complaints table if it does not exist and optionally seed sample data."""
    global _db_initialized
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_no TEXT UNIQUE NOT NULL,
                student_name TEXT DEFAULT '',
                student_id TEXT DEFAULT '',
                complaint TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'English',
                department TEXT NOT NULL,
                urgency TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                assigned_unit TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                evidence_image TEXT
            )
            """
        )
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'faculty', 'student')),
                full_name TEXT NOT NULL,
                student_number TEXT UNIQUE,
                department TEXT NOT NULL DEFAULT '',
                semester INTEGER,
                active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                student_number TEXT NOT NULL UNIQUE,
                department TEXT NOT NULL,
                semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 12),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS faculty (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                department TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 12),
                faculty_id INTEGER REFERENCES faculty(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                semester INTEGER NOT NULL,
                deadline TEXT NOT NULL,
                instructions_path TEXT,
                faculty_id INTEGER NOT NULL REFERENCES faculty(id),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                assignment_id INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                file_path TEXT NOT NULL,
                submitted_at TEXT NOT NULL,
                marks REAL,
                feedback TEXT NOT NULL DEFAULT '',
                evaluated_at TEXT,
                UNIQUE (assignment_id, student_id)
            );
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                semester INTEGER NOT NULL,
                unit INTEGER NOT NULL CHECK (unit > 0),
                file_path TEXT NOT NULL,
                faculty_id INTEGER NOT NULL REFERENCES faculty(id),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS question_papers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                subject_name TEXT NOT NULL,
                semester INTEGER NOT NULL,
                exam_year INTEGER NOT NULL,
                exam_type TEXT NOT NULL CHECK (exam_type IN ('Internal', 'Midterm', 'Semester End')),
                file_path TEXT NOT NULL,
                faculty_id INTEGER NOT NULL REFERENCES faculty(id),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                faculty_id INTEGER NOT NULL REFERENCES faculty(id),
                attendance_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('Present', 'Absent')),
                UNIQUE (student_id, subject_id, attendance_date)
            );
            CREATE TABLE IF NOT EXISTS marks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                faculty_id INTEGER NOT NULL REFERENCES faculty(id),
                assessment_name TEXT NOT NULL,
                score REAL NOT NULL CHECK (score >= 0),
                max_score REAL NOT NULL CHECK (max_score > 0 AND score <= max_score),
                created_at TEXT NOT NULL,
                UNIQUE (student_id, subject_id, assessment_name)
            );
            CREATE INDEX IF NOT EXISTS idx_assignments_subject_deadline ON assignments(subject_id, deadline);
            CREATE INDEX IF NOT EXISTS idx_submissions_student ON submissions(student_id, assignment_id);
            CREATE INDEX IF NOT EXISTS idx_notes_subject_semester ON notes(subject_id, semester, unit);
            CREATE INDEX IF NOT EXISTS idx_question_papers_search ON question_papers(subject_name, semester, exam_year);
            CREATE INDEX IF NOT EXISTS idx_attendance_student_subject ON attendance(student_id, subject_id, attendance_date);
            CREATE INDEX IF NOT EXISTS idx_marks_student_subject ON marks(student_id, subject_id);
            """
        )
        conn.commit()

        if seed_if_empty:
            count = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
            if count == 0:
                seed_sample_data(conn)
        _db_initialized = True
    finally:
        conn.close()


def seed_sample_data(conn: Optional[sqlite3.Connection] = None) -> int:
    """Insert sample student complaint records if their ticket_no is missing."""
    owns_conn = conn is None
    if owns_conn:
        ensure_db_ready(seed_if_empty=False)
        conn = get_connection()
    try:
        now = get_timestamp()
        inserted = 0
        for row in SEED_COMPLAINTS:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO complaints (
                    ticket_no, student_name, student_id, complaint, language,
                    department, urgency, status, assigned_unit, updated_at, evidence_image
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["ticket_no"],
                    row["student_name"],
                    row["student_id"],
                    row["complaint"],
                    row["language"],
                    row["department"],
                    row["urgency"],
                    row["status"],
                    row["assigned_unit"],
                    now,
                    row["evidence_image"],
                ),
            )
            inserted += cursor.rowcount
        conn.commit()
        return inserted
    finally:
        if owns_conn:
            conn.close()


def generate_next_ticket_no(conn: sqlite3.Connection) -> str:
    """Generate the next unique ticket ID starting from STU-2001."""
    rows = conn.execute("SELECT ticket_no FROM complaints").fetchall()
    max_num = 2000
    for row in rows:
        ticket_no = str(row["ticket_no"])
        if ticket_no.startswith("STU-"):
            suffix = ticket_no.replace("STU-", "", 1)
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
    return f"STU-{max_num + 1}"


def create_complaint(
    complaint: str,
    language: str,
    department: str,
    urgency: str,
    assigned_unit: str,
    student_name: str = "",
    student_id: str = "",
    evidence_image: Optional[str] = None,
    status: str = "Assigned to Department",
) -> Dict[str, Any]:
    """Insert a new student complaint and return the created row."""
    ensure_db_ready(seed_if_empty=True)
    conn = get_connection()
    try:
        ticket_no = generate_next_ticket_no(conn)
        updated_at = get_timestamp()
        cursor = conn.execute(
            """
            INSERT INTO complaints (
                ticket_no, student_name, student_id, complaint, language,
                department, urgency, status, assigned_unit, updated_at, evidence_image
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticket_no,
                student_name.strip(),
                student_id.strip(),
                complaint.strip(),
                language,
                department,
                urgency,
                status,
                assigned_unit,
                updated_at,
                evidence_image,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM complaints WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def list_complaints(
    department: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Retrieve complaints with optional parameterized filters."""
    ensure_db_ready(seed_if_empty=True)
    conn = get_connection()
    try:
        clauses: List[str] = []
        params: List[Any] = []

        if department and department.lower() != "all" and department != "All Departments":
            clauses.append("department = ?")
            params.append(department)

        if status and status.lower() != "all":
            clauses.append("status = ?")
            params.append(status)

        if search and search.strip():
            like_term = f"%{search.strip()}%"
            clauses.append(
                "(ticket_no LIKE ? OR complaint LIKE ? OR department LIKE ? OR student_name LIKE ? OR student_id LIKE ? OR assigned_unit LIKE ?)"
            )
            params.extend([like_term] * 6)

        query = "SELECT * FROM complaints"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY id DESC"

        rows = conn.execute(query, tuple(params)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_dashboard_metrics() -> Dict[str, Any]:
    """Compute live summary KPIs and per-department active/total counts from SQLite."""
    ensure_db_ready(seed_if_empty=True)
    conn = get_connection()
    try:
        total = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
        in_progress_assigned = conn.execute(
            "SELECT COUNT(*) FROM complaints WHERE status IN (?, ?)",
            ("Assigned to Department", "In Progress"),
        ).fetchone()[0]
        open_count = conn.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = ?",
            ("Open",),
        ).fetchone()[0]
        high_urgency_active = conn.execute(
            "SELECT COUNT(*) FROM complaints WHERE urgency = ? AND status != ?",
            ("High", "Solved"),
        ).fetchone()[0]
        solved = conn.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = ?",
            ("Solved",),
        ).fetchone()[0]

        dept_active = {dept: 0 for dept in DEPARTMENTS}
        dept_total = {dept: 0 for dept in DEPARTMENTS}

        active_rows = conn.execute(
            """
            SELECT department, COUNT(*) AS cnt
            FROM complaints
            WHERE status != ?
            GROUP BY department
            """,
            ("Solved",),
        ).fetchall()
        for row in active_rows:
            if row["department"] in dept_active:
                dept_active[row["department"]] = row["cnt"]

        total_rows = conn.execute(
            """
            SELECT department, COUNT(*) AS cnt
            FROM complaints
            GROUP BY department
            """
        ).fetchall()
        for row in total_rows:
            if row["department"] in dept_total:
                dept_total[row["department"]] = row["cnt"]

        return {
            "stats": {
                "total": total,
                "open": open_count,
                "in_progress_assigned": in_progress_assigned,
                "high_urgency_active": high_urgency_active,
                "solved": solved,
            },
            "department_counts": dept_active,
            "department_totals": dept_total,
        }
    finally:
        conn.close()


def update_complaint_status(ticket_identifier: str, new_status: str) -> Optional[Dict[str, Any]]:
    """Update status and updated_at timestamp by ticket_no (e.g. STU-2001) or numeric id."""
    if new_status not in VALID_STATUSES:
        raise ValueError(f"Invalid status. Allowed values: {', '.join(VALID_STATUSES)}")

    ensure_db_ready(seed_if_empty=True)
    conn = get_connection()
    try:
        updated_at = get_timestamp()
        if str(ticket_identifier).isdigit():
            row = conn.execute(
                "SELECT * FROM complaints WHERE id = ?",
                (int(ticket_identifier),),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM complaints WHERE ticket_no = ?",
                (str(ticket_identifier).strip().upper(),),
            ).fetchone()

        if not row:
            return None

        conn.execute(
            "UPDATE complaints SET status = ?, updated_at = ? WHERE id = ?",
            (new_status, updated_at, row["id"]),
        )
        conn.commit()
        updated_row = conn.execute(
            "SELECT * FROM complaints WHERE id = ?",
            (row["id"],),
        ).fetchone()
        return dict(updated_row)
    finally:
        conn.close()


def clear_all_complaints() -> List[str]:
    """Delete all complaint rows and return any stored evidence image paths."""
    ensure_db_ready(seed_if_empty=False)
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT evidence_image FROM complaints WHERE evidence_image IS NOT NULL"
        ).fetchall()
        images = [r["evidence_image"] for r in rows if r["evidence_image"]]
        conn.execute("DELETE FROM complaints")
        conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", ("complaints",))
        conn.commit()
        return images
    finally:
        conn.close()
