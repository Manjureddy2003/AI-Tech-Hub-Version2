from __future__ import annotations

import logging
import sys
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Support running this file directly: `python backend/main.py`.
if __package__ is None or __package__ == "":
    project_root = Path(__file__).resolve().parent.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

from backend.app.api.routes.health import router as health_router
from backend.app.api.routes.chat import router as chat_router
from backend.app.api.routes.auth import router as auth_router
from backend.app.api.routes.admin import router as admin_router
from backend.app.api.routes.roadmaps import router as roadmaps_router
from backend.app.api.routes.resume_agent import router as resume_agent_router
from backend.app.api.routes.resume import public_router as resume_public_router, router as resume_router
from backend.app.api.routes.job_agent import public_router as job_agent_public_router, router as job_agent_router
from backend.app.api.routes.mentor import memory_router as mentor_memory_router, router as mentor_router
from backend.app.api.routes.payments import router as payments_router
from backend.app.api.routes.referrals import router as referrals_router
from backend.app.api.routes.legal import router as legal_router
from backend.app.core.config import get_settings
from backend.app.db.mentor_db import init_mentor_db
from backend.app.services.payment_service import require_product_access
from backend.app.services.activity_service import record_user_activity

load_dotenv()
settings = get_settings()
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    docs_url=f"{settings.api_prefix}/docs",
    redoc_url=f"{settings.api_prefix}/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    # Allow local frontend dev servers even when Vite picks a different port.
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix=settings.api_prefix)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(admin_router, prefix=settings.api_prefix)
app.include_router(chat_router, prefix=settings.api_prefix)
app.include_router(
    roadmaps_router,
    prefix=settings.api_prefix,
    dependencies=[Depends(require_product_access("roadmaps"))],
)
app.include_router(
    resume_agent_router,
    prefix=settings.api_prefix,
    dependencies=[Depends(require_product_access("resume-builder"))],
)
app.include_router(
    resume_router,
    prefix=settings.api_prefix,
    dependencies=[Depends(require_product_access("resume-builder"))],
)
app.include_router(resume_public_router, prefix=settings.api_prefix)
app.include_router(
    job_agent_router,
    prefix=settings.api_prefix,
    dependencies=[Depends(require_product_access("ai-job-agent"))],
)
app.include_router(job_agent_public_router, prefix=settings.api_prefix)
app.include_router(mentor_router, prefix=settings.api_prefix)
app.include_router(mentor_memory_router, prefix=settings.api_prefix)
app.include_router(payments_router, prefix=settings.api_prefix)
app.include_router(referrals_router, prefix=settings.api_prefix)
app.include_router(legal_router, prefix=settings.api_prefix)


app.middleware("http")(record_user_activity)


@app.on_event("startup")
async def initialize_mentor_agent() -> None:
    if settings.mentor_memory_enabled:
        try:
            init_mentor_db(settings)
        except Exception as exc:
            logger.warning("Mentor memory database could not be initialized: %s", exc)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": settings.app_name,
        "status": "running",
        "docs": f"{settings.api_prefix}/docs",
    }
