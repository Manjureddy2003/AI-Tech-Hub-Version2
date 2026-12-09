from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from backend.app.core.config import get_settings
from backend.app.models.resume_agent import (
    ResumeAgentEditRequest,
    ResumeAgentMessageRequest,
    ResumeAgentMessageResponse,
    ResumeAgentStartResponse,
    ResumeAgentStateResponse,
    ResumeAgentUploadResponse,
)
from backend.app.services.auth_service import AuthenticatedUser, get_current_user
from backend.app.services.resume_agent import ResumeAgentService
from backend.app.services.resume_parser import HybridResumeParser

router = APIRouter(tags=["resume-agent"])
settings = get_settings()
resume_agent_service = ResumeAgentService()
resume_parser = HybridResumeParser(settings)


@router.post("/resume-agent/start", response_model=ResumeAgentStartResponse)
def start_resume_agent(user: AuthenticatedUser = Depends(get_current_user)) -> ResumeAgentStartResponse:
    return resume_agent_service.start_session(user.id)


@router.get("/resume-agent/{session_id}", response_model=ResumeAgentStateResponse)
def get_resume_agent_state(session_id: str, user: AuthenticatedUser = Depends(get_current_user)) -> ResumeAgentStateResponse:
    return resume_agent_service.get_state(session_id, user.id)


@router.post("/resume-agent/message", response_model=ResumeAgentMessageResponse)
def continue_resume_agent(
    payload: ResumeAgentMessageRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ResumeAgentMessageResponse:
    return resume_agent_service.handle_message(payload.session_id, user.id, payload.message)


@router.patch("/resume-agent/answer", response_model=ResumeAgentStateResponse)
def edit_resume_agent_answer(
    payload: ResumeAgentEditRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ResumeAgentStateResponse:
    return resume_agent_service.edit_profile_field(
        payload.session_id,
        user.id,
        payload.field_name,
        payload.value,
    )


@router.post("/resume-agent/upload", response_model=ResumeAgentUploadResponse)
async def upload_resume_to_agent(
    session_id: str = Form(...),
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ResumeAgentUploadResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Please choose a resume file to upload.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    try:
        parsed_resume, _used_ai, warnings = resume_parser.parse(file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive API path
        raise HTTPException(status_code=500, detail="Resume parsing failed. Please try another file.") from exc

    return resume_agent_service.apply_uploaded_resume(session_id, user.id, parsed_resume, warnings)
