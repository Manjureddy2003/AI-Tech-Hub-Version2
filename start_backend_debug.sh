#!/bin/bash
# Start the backend with debug logging
cd backend
export PYTHONUNBUFFERED=1
python -m uvicorn app.main:app --reload --log-level debug --host 0.0.0.0 --port 8000
