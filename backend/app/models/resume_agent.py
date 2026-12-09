from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from backend.app.models.resume import ParsedResumeData


class ResumeAgentStartResponse(BaseModel):
    session_id: str
    stage: str
    assistant_message: str
    quick_actions: list[str] = Field(default_factory=list)
    focus_field: str | None = None
    draft_resume: ParsedResumeData = Field(default_factory=ParsedResumeData)
    suggested_skills: list[str] = Field(default_factory=list)
    completed: bool = False
    warnings: list[str] = Field(default_factory=list)


class ResumeAgentMessageRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=120)
    message: str = Field(..., min_length=1, max_length=2000)


class ResumeAgentEditRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=120)
    field_name: str = Field(..., min_length=1, max_length=80)
    value: str = Field(default="", max_length=4000)


class ResumeAgentMessageResponse(BaseModel):
    session_id: str
    stage: str
    assistant_message: str
    quick_actions: list[str] = Field(default_factory=list)
    focus_field: str | None = None
    draft_resume: ParsedResumeData
    suggested_skills: list[str] = Field(default_factory=list)
    completed: bool = False
    warnings: list[str] = Field(default_factory=list)


class ResumeAgentStateResponse(BaseModel):
    session_id: str
    stage: str
    draft_resume: ParsedResumeData
    focus_field: str | None = None
    suggested_skills: list[str] = Field(default_factory=list)
    completed: bool = False


class ResumeAgentUploadResponse(BaseModel):
    session_id: str
    stage: str
    assistant_message: str
    quick_actions: list[str] = Field(default_factory=list)
    focus_field: str | None = None
    draft_resume: ParsedResumeData
    suggested_skills: list[str] = Field(default_factory=list)
    completed: bool = False
    warnings: list[str] = Field(default_factory=list)


ResumeAgentStage = Literal[
    "awaiting_choice",
    "awaiting_upload",
    "collecting",
    "verifying",
    "completed",
]
