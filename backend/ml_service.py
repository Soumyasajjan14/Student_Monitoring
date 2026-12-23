"""
ML inference and language detection service for SmartCampus.
Loads the two trained Scikit-learn models (department and urgency) using joblib,
and automatically trains them on first startup if model files are missing.
"""

import os
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from backend.train_models import (
    DEPARTMENT_MODEL_PATH,
    TRAINING_DATA,
    URGENCY_MODEL_PATH,
    build_classifier,
    train_and_save,
)

IS_VERCEL = bool(os.environ.get("VERCEL"))

# Default assigned unit per department + keyword-based sub-unit routing
DEPARTMENT_UNITS: Dict[str, str] = {
    "Academics": "Academic Affairs & Faculty Cell",
    "Examination": "Controller of Examinations Cell",
    "Administration": "Campus Administration Office",
    "Hostel": "Hostel Warden & Maintenance Unit",
    "Library": "Central Library Services Desk",
    "Accounts & Fees": "Accounts & Fee Reconciliation Unit",
    "Placement & Training": "Training & Placement Cell",
}

SUB_UNIT_RULES: Dict[str, list[Tuple[tuple[str, ...], str]]] = {
    "Academics": [
        (("projector", "smart board", "mic", "speaker", "fan", "light", "desk", "bench", "प्रोजेक्टर", "ಪ್ರೊಜೆಕ್ಟರ್"), "Classroom AV & Facilities Support"),
        (("lab", "computer", "equipment", "reagent", "लैब", "ಲ್ಯಾಬ್"), "Laboratory Infrastructure Unit"),
        (("attendance", "absent", "shortage", "उपस्थिति", "ಹಾಜರಾತಿ"), "Attendance & Timetable Committee"),
        (("teacher", "professor", "faculty", "syllabus", "class", "शिक्षक", "अध्यापक", "ಅಧ್ಯಾಪಕರು"), "HOD & Faculty Review Desk"),
    ],
    "Examination": [
        (("result", "mark", "grade", "cgpa", "marksheet", "परिणाम", "अंक", "ಫಲಿತಾಂಶ", "ಅಂಕಪಟ್ಟಿ"), "Results & Evaluation Cell"),
        (("hall ticket", "admit", "timetable", "date sheet", "हॉल टिकट", "ಹಾಲ್ ಟಿಕೆಟ್"), "Exam Scheduling & Hall Ticket Desk"),
        (("revaluation", "rechecking", "photocopy", "script", "पुनर्मूल्यांकन", "ಮರುಮೌಲ್ಯಮಾಪನ"), "Revaluation & Script Review Unit"),
        (("transcript", "certificate", "degree", "provisional"), "Certificates & Transcripts Office"),
    ],
    "Administration": [
        (("id card", "bonafide", "transfer", "migration", "certificate", "पहचान पत्र", "बोनाफाइड", "ಗುರುತಿನ ಚೀಟಿ", "ಪ್ರಮಾಣಪತ್ರ"), "Student Records & Certificates"),
        (("bus", "transport", "parking", "pass", "बस", "ಬಸ್"), "Transport & Security Division"),
        (("ragging", "security", "guard", "safety", "emergency", "medical"), "Campus Safety & Anti-Ragging Squad"),
        (("wifi", "portal", "email", "erp", "login", "वाईफाई", "ವೈಫೈ"), "Campus IT & ERP Helpdesk"),
    ],
    "Hostel": [
        (("water", "drinking", "tap", "bathroom", "washroom", "drain", "clean", "dirty", "पानी", "बाथरूम", "ನೀರು", "ಶೌಚಾಲಯ"), "Hostel Warden & Sanitation Unit"),
        (("food", "mess", "dinner", "lunch", "breakfast", "insect", "खाना", "मेस", "ಊಟ", "ಮೆಸ್"), "Hostel Mess & Food Hygiene Committee"),
        (("power", "electric", "geyser", "fan", "wifi", "lock", "door", "roof", "बिजली", "ವಿದ್ಯುತ್"), "Hostel Maintenance & Electrical Unit"),
    ],
    "Library": [
        (("fine", "overdue", "renew", "clearance", "card", "जुर्माना", "ದಂಡ"), "Circulation & Membership Desk"),
        (("digital", "journal", "pdf", "ieee", "online", "catalog", "printer", "photocopy", "डिजिटल", "ಡಿಜಿಟಲ್"), "Digital Library & IT Resources"),
        (("book", "textbook", "edition", "reference", "किताब", "पुस्तक", "ಪುಸ್ತಕ"), "Central Book Lending Desk"),
        (("noise", "ac", "chair", "table", "timing", "शोर", "ಗದ್ದಲ"), "Reading Hall Administration"),
    ],
    "Accounts & Fees": [
        (("deducted", "double", "upi", "payment", "gateway", "challan", "receipt", "कट गया", "ಕಡಿತ"), "Fee Reconciliation Counter"),
        (("scholarship", "concession", "loan", "छात्रवृत्ति", "ವಿದ್ಯಾರ್ಥಿವೇತನ"), "Scholarships & Financial Aid Desk"),
        (("refund", "deposit", "caution", "रिफंड", "ಮರುಪಾವತಿ"), "Refunds & Deposit Settlement Unit"),
    ],
    "Placement & Training": [
        (("training", "workshop", "aptitude", "mock", "resume", "bootcamp", "प्रशिक्षण", "ತರಬೇತಿ"), "Training & Career Readiness Cell"),
        (("noc", "internship", "stipend", "इंटर्नशिप", "ಇಂಟರ್ನ್‌ಶಿಪ್"), "Internship & Industry Relations"),
        (("offer", "interview", "drive", "company", "shortlist", "opportunity", "ऑफर", "ಆಫರ್"), "Campus Recruitment & Drives Desk"),
    ],
}


def detect_language(text: str, selected_language: Optional[str] = None) -> str:
    """
    Detect complaint language using Unicode script ranges (Kannada, Devanagari/Hindi, English).
    Falls back to the user-selected language if the text has no clear script indicator.
    """
    if not text:
        return selected_language if selected_language in {"English", "Kannada", "Hindi"} else "English"

    kannada_chars = sum(1 for ch in text if "\u0C80" <= ch <= "\u0CFF")
    hindi_chars = sum(1 for ch in text if "\u0900" <= ch <= "\u097F")
    latin_chars = sum(1 for ch in text if ("A" <= ch <= "Z") or ("a" <= ch <= "z"))

    if kannada_chars >= 2 and kannada_chars >= hindi_chars:
        return "Kannada"
    if hindi_chars >= 2 and hindi_chars >= kannada_chars:
        return "Hindi"
    if latin_chars > 0:
        return "English"
    if selected_language in {"English", "Kannada", "Hindi"}:
        return selected_language
    return "English"


def resolve_assigned_unit(department: str, text: str) -> str:
    """Choose a specific unit inside the ML-predicted department."""
    lowered = text.lower()
    for keywords, unit_name in SUB_UNIT_RULES.get(department, []):
        if any(keyword in lowered for keyword in keywords):
            return unit_name
    return DEPARTMENT_UNITS.get(department, "Student Grievance Redressal Cell")


class GrievanceClassifierService:
    """Holds loaded joblib ML pipelines for Department and Urgency prediction."""

    def __init__(self) -> None:
        self.dept_model = None
        self.urgency_model = None
        self.last_error: Optional[str] = None

    def _train_in_memory(self) -> None:
        texts = [row[0] for row in TRAINING_DATA]
        departments = [row[1] for row in TRAINING_DATA]
        urgencies = [row[2] for row in TRAINING_DATA]

        dept_model = build_classifier()
        dept_model.fit(texts, departments)
        urg_model = build_classifier()
        urg_model.fit(texts, urgencies)

        self.dept_model = dept_model
        self.urgency_model = urg_model

    def load_models(self) -> None:
        if self.dept_model is not None and self.urgency_model is not None:
            return
        try:
            import joblib

            dept_exists = Path(DEPARTMENT_MODEL_PATH).exists()
            urg_exists = Path(URGENCY_MODEL_PATH).exists()
            if dept_exists and urg_exists:
                self.dept_model = joblib.load(DEPARTMENT_MODEL_PATH)
                self.urgency_model = joblib.load(URGENCY_MODEL_PATH)
            elif not IS_VERCEL:
                train_and_save()
                self.dept_model = joblib.load(DEPARTMENT_MODEL_PATH)
                self.urgency_model = joblib.load(URGENCY_MODEL_PATH)
            else:
                self._train_in_memory()
            self.last_error = None
        except Exception as exc:
            self.last_error = str(exc)
            # Graceful fallback for read-only serverless environments or wheel version mismatches
            self._train_in_memory()

    def predict(self, complaint_text: str, selected_language: Optional[str] = None) -> Dict[str, Any]:
        """Classify complaint department, urgency, language, confidence, and assigned unit."""
        if self.dept_model is None or self.urgency_model is None:
            self.load_models()

        cleaned = complaint_text.strip()
        language = detect_language(cleaned, selected_language)

        department = str(self.dept_model.predict([cleaned])[0])
        dept_proba = self.dept_model.predict_proba([cleaned])[0]
        dept_confidence = round(float(max(dept_proba)) * 100, 1)

        urgency = str(self.urgency_model.predict([cleaned])[0])
        urg_proba = self.urgency_model.predict_proba([cleaned])[0]
        urg_confidence = round(float(max(urg_proba)) * 100, 1)

        assigned_unit = resolve_assigned_unit(department, cleaned)

        return {
            "language": language,
            "department": department,
            "department_confidence": dept_confidence,
            "urgency": urgency,
            "urgency_confidence": urg_confidence,
            "assigned_unit": assigned_unit,
        }


classifier_service = GrievanceClassifierService()
