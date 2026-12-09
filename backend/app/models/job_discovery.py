from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


VerificationStatus = Literal[
    "verified_active",
    "recently_active",
    "verification_pending",
    "verification_failed",
    "expired",
    "closed",
]


class CompanySourceRecord(BaseModel):
    id: str = ""
    company_name: str = ""
    company_domain: str = ""
    career_url: str = ""
    ats_provider: str = "custom"
    board_identifier: str = ""
    discovered_from: str = ""
    verification_status: VerificationStatus = "verification_pending"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    enabled: bool = True
    discovered_automatically: bool = True
    metadata_json: dict = Field(default_factory=dict)


class NormalizedJobPosting(BaseModel):
    id: str = ""
    company_source_id: str = ""
    source_job_id: str = ""
    requisition_id: str = ""
    company_name: str = ""
    company_domain: str = ""
    company_category: str = ""
    title: str = ""
    normalized_title: str = ""
    department: str = ""
    location: str = ""
    country: str = ""
    work_mode: Literal["remote", "hybrid", "onsite", "unknown"] = "unknown"
    employment_type: str = ""
    minimum_experience: float | None = None
    maximum_experience: float | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str = ""
    salary_period: str = ""
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    education_requirements: list[str] = Field(default_factory=list)
    description: str = ""
    apply_url: str = ""
    career_page_url: str = ""
    source_url: str = ""
    additional_source_urls: list[str] = Field(default_factory=list)
    source_type: str = "official_career"
    ats_provider: str = "custom"
    published_at: datetime | None = None
    valid_through: datetime | None = None
    last_verified_at: datetime | None = None
    verification_status: VerificationStatus = "verification_pending"
    source_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    is_active: bool = True
    source_evidence: dict[str, list[str]] = Field(default_factory=dict)


class RequirementMatchEvidence(BaseModel):
    requirement: str
    requirement_type: Literal["required", "preferred"]
    match_status: Literal["matched", "partial", "not_found", "needs_confirmation"]
    resume_evidence: list[str] = Field(default_factory=list)
    source_sentence: str = ""
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class DeterministicMatchResult(BaseModel):
    score: int = Field(default=0, ge=0, le=100)
    required_matched: int = 0
    required_total: int = 0
    breakdown: dict[str, int] = Field(default_factory=dict)
    evidence: list[RequirementMatchEvidence] = Field(default_factory=list)
    match_reasons: list[str] = Field(default_factory=list)
    partial_matches: list[str] = Field(default_factory=list)
    missing_required: list[str] = Field(default_factory=list)
    missing_preferred: list[str] = Field(default_factory=list)
