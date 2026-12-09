@echo off
REM Start the backend with debug logging for Windows
cd backend
set PYTHONUNBUFFERED=1
python -m uvicorn app.main:app --reload --log-level debug
pause
