@echo off
cd /d "%~dp0"
echo Starting SmartCampus - Student Monitoring System...
echo Open http://127.0.0.1:8000 in your browser once ready.
echo.
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
