"""
FastAPI Backend for SmartCampus – Student Monitoring & Grievance Management System.

REST API Endpoints:
- POST   /api/complaints                     Submit a new complaint (JSON or multipart/form-data)
- GET    /api/complaints                     Retrieve complaints + live stats + department counts
- PATCH  /api/complaints/{ticket_id}/status  Update complaint status
- DELETE /api/complaints/clear               Clear all complaint records
- POST   /api/complaints/seed                Restore demo sample records
- GET    /api/health                         Service health check
"""

from contextlib import asynccontextmanager
import os
from pathlib import Path
import sys
import tempfile
from typing import Optional
import uuid

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.database import (
    DEPARTMENTS,
    VALID_STATUSES,
    clear_all_complaints,
    create_complaint,
    get_dashboard_metrics,
    init_db,
    list_complaints,
    seed_sample_data,
    update_complaint_status,
)
from backend.academic import bootstrap_admin, router as academic_router, set_upload_root
from backend.ml_service import classifier_service

IS_VERCEL = bool(os.environ.get("VERCEL"))
FRONTEND_DIR = BASE_DIR / "frontend"
UPLOADS_DIR = (Path(tempfile.gettempdir()) / "smartcampus" / "uploads") if IS_VERCEL else (BASE_DIR / "uploads")

try:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    pass
set_upload_root(UPLOADS_DIR)
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB

@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    try:
        init_db(seed_if_empty=True)
        bootstrap_admin()
    except Exception:
        pass
    yield


app = FastAPI(
    title="SmartCampus – Student Monitoring & Grievance Management API",
    description="AI/ML-powered multilingual student grievance intake, routing, and monitoring portal.",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(academic_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class StatusUpdateRequest(BaseModel):
    status: str = Field(..., description="New workflow status")


def _save_upload(filename: str, content: bytes) -> str:
    """Validate and save uploaded evidence image into /uploads."""
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=400,
            detail="Evidence image is too large. Maximum allowed size is 5 MB.",
        )

    suffix = Path(filename or "").suffix.lower()
    if suffix not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported image format. Please upload PNG, JPG, JPEG, WEBP, or GIF.",
        )

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    evidence_dir = UPLOADS_DIR / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"evidence_{uuid.uuid4().hex[:12]}{suffix}"
    target = evidence_dir / unique_name
    target.write_bytes(content)
    return f"/uploads/evidence/{unique_name}"


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": "SmartCampus Student Monitoring System",
        "environment": "vercel" if IS_VERCEL else "local",
        "departments": DEPARTMENTS,
        "frontend_found": FRONTEND_DIR.exists(),
        "models_loaded": (
            classifier_service.dept_model is not None
            and classifier_service.urgency_model is not None
        ),
        "model_note": classifier_service.last_error,
    }


@app.get("/api/complaints")
def api_get_complaints(
    department: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
):
    complaints = list_complaints(department=department, status=status, search=search)
    metrics = get_dashboard_metrics()
    return {
        "complaints": complaints,
        "departments": DEPARTMENTS,
        "statuses": VALID_STATUSES,
        **metrics,
    }


@app.post("/api/complaints", status_code=201)
async def api_create_complaint(request: Request):
    """
    Accepts either application/json or multipart/form-data (for camera/image upload).
    Automatically detects language, classifies department & urgency using trained ML models,
    generates a unique STU ticket number, and stores the record in SQLite.
    """
    content_type = request.headers.get("content-type", "").lower()
    complaint_text = ""
    selected_language = "English"
    student_name = ""
    student_id = ""
    evidence_image_path: Optional[str] = None

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        complaint_text = str(form.get("complaint") or "").strip()
        selected_language = str(form.get("language") or "English").strip()
        student_name = str(form.get("student_name") or "").strip()
        student_id = str(form.get("student_id") or "").strip()

        upload = form.get("evidence_image")
        if upload is not None and hasattr(upload, "filename") and upload.filename:
            raw_bytes = await upload.read()
            if raw_bytes:
                evidence_image_path = _save_upload(upload.filename, raw_bytes)
    else:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid request body.")

        complaint_text = str(body.get("complaint") or "").strip()
        selected_language = str(body.get("language") or "English").strip()
        student_name = str(body.get("student_name") or "").strip()
        student_id = str(body.get("student_id") or "").strip()

    if len(complaint_text) < 5:
        raise HTTPException(
            status_code=422,
            detail="Please describe the complaint in at least 5 characters.",
        )
    if len(complaint_text) > 1500:
        raise HTTPException(
            status_code=422,
            detail="Complaint description must be 1500 characters or fewer.",
        )

    prediction = classifier_service.predict(complaint_text, selected_language)

    record = create_complaint(
        complaint=complaint_text,
        language=prediction["language"],
        department=prediction["department"],
        urgency=prediction["urgency"],
        assigned_unit=prediction["assigned_unit"],
        student_name=student_name,
        student_id=student_id,
        evidence_image=evidence_image_path,
        status="Assigned to Department",
    )

    metrics = get_dashboard_metrics()
    return {
        "message": f"Complaint submitted and routed to {record['department']}.",
        "complaint": record,
        "prediction": prediction,
        **metrics,
    }


@app.patch("/api/complaints/{ticket_id}/status")
def api_update_status(ticket_id: str, payload: StatusUpdateRequest):
    if payload.status not in VALID_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status '{payload.status}'. Must be one of: {', '.join(VALID_STATUSES)}.",
        )

    try:
        updated = update_complaint_status(ticket_id, payload.status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not updated:
        raise HTTPException(
            status_code=404,
            detail=f"Complaint ticket '{ticket_id}' not found.",
        )

    metrics = get_dashboard_metrics()
    return {
        "message": f"Ticket {updated['ticket_no']} updated to '{updated['status']}'.",
        "complaint": updated,
        **metrics,
    }


@app.delete("/api/complaints/clear")
def api_clear_complaints():
    image_paths = clear_all_complaints()
    for rel_path in image_paths:
        relative_path = str(rel_path).replace("\\", "/").removeprefix("/uploads/").removeprefix("uploads/")
        file_path = (UPLOADS_DIR / relative_path).resolve()
        try:
            file_path.relative_to(UPLOADS_DIR.resolve())
        except ValueError:
            continue
        if file_path.exists() and file_path.is_file():
            try:
                file_path.unlink()
            except OSError:
                pass

    metrics = get_dashboard_metrics()
    return {
        "message": "All complaint records have been cleared.",
        **metrics,
    }


@app.post("/api/complaints/seed")
def api_seed_complaints():
    inserted = seed_sample_data()
    metrics = get_dashboard_metrics()
    return {
        "message": f"Restored {inserted} sample student complaint records.",
        **metrics,
    }


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal server error: {str(exc)}"},
    )


# Mount static assets safely and serve frontend SPA
try:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")
except Exception:
    pass

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/uploads/{filename}")
def serve_upload_fallback(filename: str):
    target = UPLOADS_DIR / Path(filename).name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Uploaded image not found.")
    return FileResponse(target)


@app.get("/static/{file_path:path}")
def serve_static_fallback(file_path: str):
    target = (FRONTEND_DIR / file_path).resolve()
    if not str(target).startswith(str(FRONTEND_DIR.resolve())) or not target.is_file():
        raise HTTPException(status_code=404, detail="Static file not found.")
    return FileResponse(target)


@app.get("/")
def serve_index():
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=500, detail="Frontend index.html is missing from deployment bundle.")
    return FileResponse(index_path)
