from __future__ import annotations

from typing import List, Literal

from pydantic import BaseModel, Field


class RoadmapFile(BaseModel):
    id: str = Field(default="", max_length=160)
    name: str = Field(..., min_length=1, max_length=240)
    url: str = Field(..., min_length=1, max_length=1000)
    label: str = Field(default="", max_length=80)
    preview_url: str = Field(default="", max_length=1000)
    download_url: str = Field(default="", max_length=1000)
    path: str = Field(default="", max_length=1000)
    mime_type: str = Field(default="", max_length=160)
    size_label: str = Field(default="", max_length=40)
    text_content: str = Field(default="", max_length=15000)


class RoadmapEntry(BaseModel):
    id: str = Field(..., min_length=1, max_length=120)
    title: str = Field(..., min_length=1, max_length=180)
    category: str = Field(default="", max_length=120)
    role: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=1200)
    keywords: List[str] = Field(default_factory=list)
    files: List[RoadmapFile] = Field(default_factory=list)


class RoadmapSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=240)


class RoadmapIntentRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=240)


class RoadmapIntentResponse(BaseModel):
    status: Literal["clear", "clarify", "unknown"]
    normalized_query: str = Field(default="", max_length=240)
    question: str = Field(default="", max_length=500)
    options: List[str] = Field(default_factory=list, max_length=4)
    used_ai: bool = False


class RoadmapSearchResponse(BaseModel):
    matched: bool
    query: str
    result: RoadmapEntry | None = None
    suggestions: List[str] = Field(default_factory=list)
    message: str = Field(default="")
    guidance: str = Field(default="")
    status_note: str = Field(default="")
    source: str = Field(default="manifest", max_length=40)
    indexed_files: int = Field(default=0, ge=0)
    synced_at: str = Field(default="", max_length=80)


class RoadmapIndexStatusResponse(BaseModel):
    configured: bool
    ready: bool
    sync_running: bool = Field(default=False)
    source: str = Field(default="drive_index", max_length=40)
    root_folder_id: str = Field(default="", max_length=160)
    indexed_files: int = Field(default=0, ge=0)
    indexed_folders: int = Field(default=0, ge=0)
    synced_at: str = Field(default="", max_length=80)
    message: str = Field(default="", max_length=500)


class RoadmapIndexSyncResponse(BaseModel):
    success: bool
    indexed_files: int = Field(default=0, ge=0)
    indexed_folders: int = Field(default=0, ge=0)
    synced_at: str = Field(default="", max_length=80)
    message: str = Field(default="", max_length=500)
