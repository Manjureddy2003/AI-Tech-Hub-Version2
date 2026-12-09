from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.app.models.resume import ParsedResumeData


class ResumeAnalysisResponse(BaseModel):
    """Response from the resume analysis step."""

    resume_upload_id: str = Field(default="")
    persistence_status: str = Field(default="")
    name: str = Field(default="")
    current_role: str = Field(default="")
    experience_years: str = Field(default="")
    skills: list[str] = Field(default_factory=list)
    education: str = Field(default="")
    resume_score: int = Field(default=0, ge=0, le=100)
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    recommended_roles: list[str] = Field(default_factory=list)
    summary: str = Field(default="")


class JobPosting(BaseModel):
    """A single job posting result."""

    title: str
    company: str
    location: str
    description: str = Field(default="")
    url: str
    source: str  # linkedin / naukri / google / indeed
    posted_at: str = Field(default="")
    salary: str = Field(default="")
    work_mode: str = Field(default="")
    experience: str = Field(default="")
    required_skills: list[str] = Field(default_factory=list)
    resume_match_score: int = Field(default=0, ge=0, le=100)
    match_reasons: list[str] = Field(default_factory=list)
    missing_requirements: list[str] = Field(default_factory=list)
    posting_type: Literal["real", "external_search"] = "real"
    verification_status: Literal[
        "verified_active",
        "recently_active",
        "verification_pending",
        "verification_failed",
        "expired",
        "closed",
        "unverified",
    ] = "unverified"
    career_source: str = Field(default="")
    verification_reason: str = Field(default="")
    source_job_id: str = ""
    requisition_id: str = ""
    company_domain: str = ""
    career_page_url: str = ""
    ats_provider: str = ""
    source_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    preferred_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    minimum_experience: float | None = None
    maximum_experience: float | None = None
    last_verified_at: str = ""
    required_matched: int = 0
    required_total: int = 0
    match_breakdown: dict[str, int] = Field(default_factory=dict)
    match_evidence: list[dict] = Field(default_factory=list)


class JobSearchResponse(BaseModel):
    """Response from job search."""

    query: str
    location: str
    jobs: list[JobPosting] = Field(default_factory=list)
    total: int = Field(default=0)
    source_urls: dict[str, str] = Field(default_factory=dict)
    message: str = Field(default="")
    verified_count: int = Field(default=0)
    discarded_count: int = Field(default=0)
    persistence_status: Literal["saved", "disabled", "failed"] = "disabled"
    daily_limit: int = 10
    delivered_today: int = 0


class VerifiedJobSearchRequest(BaseModel):
    parsed_resume: ParsedResumeData
    role: str = Field(..., min_length=1, max_length=120)
    location: str = Field(default="", max_length=180)
    experience: str = Field(default="", max_length=80)
    salary_range: str = Field(default="", max_length=120)
    company_category: str = Field(default="", max_length=80)
    work_mode: str = Field(default="", max_length=40)
    job_type: str = Field(default="", max_length=40)
    date_posted: str = Field(default="", max_length=40)
    preferred_portals: list[str] = Field(default_factory=list)


class JobApplicationRequest(BaseModel):
    job_url: str = Field(..., min_length=4, max_length=1000)


class JobApplicationResponse(BaseModel):
    job_url: str
    applied: bool = True
    application_status: str = "Applied"
    persistence_status: Literal["saved", "disabled", "failed"] = "disabled"


class JobRequirementEvidence(BaseModel):
    requirement: str = Field(..., min_length=3, max_length=260)
    evidence: str = Field(default="", max_length=500)
    status: Literal["matched", "adjacent", "missing"] = "missing"
    confidence: Literal["high", "medium", "low"] = "low"
    rationale: str = Field(default="", max_length=500)


class TailoredBulletSuggestion(BaseModel):
    section: Literal["summary", "skills", "experience", "projects"]
    anchor: str = Field(default="", max_length=180)
    suggestion: str = Field(..., min_length=3, max_length=500)


class TailoredSectionPlan(BaseModel):
    summary_rewrite_guidance: str = Field(default="", max_length=1000)
    skills_reordering: list[str] = Field(default_factory=list)
    experience_priorities: list[str] = Field(default_factory=list)
    project_priorities: list[str] = Field(default_factory=list)
    keyword_pack: list[str] = Field(default_factory=list)
    interview_proof_stories: list[str] = Field(default_factory=list)
    bullet_suggestions: list[TailoredBulletSuggestion] = Field(default_factory=list)


class LikelyScreeningAnswer(BaseModel):
    question: str = Field(..., min_length=3, max_length=220)
    answer: str = Field(..., min_length=3, max_length=1200)


class JobFitRequest(BaseModel):
    parsed_resume: ParsedResumeData
    resume_analysis: ResumeAnalysisResponse | None = None
    candidate_profile_id: str = Field(default="")
    resume_upload_id: str = Field(default="")
    job_url: str = Field(default="", max_length=500)
    job_description: str = Field(default="", max_length=50000)
    target_role: str = Field(default="", max_length=180)
    location: str = Field(default="", max_length=180)
    experience: str = Field(default="", max_length=80)
    salary_range: str = Field(default="", max_length=120)
    company_category: str = Field(default="", max_length=80)


class JobFitResponse(BaseModel):
    job_fit_report_id: str = Field(default="")
    persistence_status: str = Field(default="")
    company: str = Field(default="")
    role_title: str = Field(default="")
    role_family: str = Field(default="")
    role_summary: str = Field(default="")
    location: str = Field(default="")
    fit_score: int = Field(default=0, ge=0, le=100)
    readiness_score: int = Field(default=0, ge=0, le=100)
    risk_score: int = Field(default=0, ge=0, le=100)
    decision_label: Literal["Apply", "Maybe", "Skip"] = "Maybe"
    top_match_reasons: list[str] = Field(default_factory=list)
    top_risks: list[str] = Field(default_factory=list)
    evidence_map: list[JobRequirementEvidence] = Field(default_factory=list)
    highlight_points: list[str] = Field(default_factory=list)
    gap_actions: list[str] = Field(default_factory=list)
    tailoring_plan: TailoredSectionPlan = Field(default_factory=TailoredSectionPlan)
    recruiter_outreach_draft: str = Field(default="")
    screening_answers: list[LikelyScreeningAnswer] = Field(default_factory=list)
    interview_focus_areas: list[str] = Field(default_factory=list)
    matched_search_title: str = Field(default="")
    jd_quality_warning: str = Field(default="")
    source_status: Literal["job_description", "url_extracted", "needs_manual_jd"] = "job_description"


class TailoredResumeExportRequest(BaseModel):
    parsed_resume: ParsedResumeData
    final_resume: ParsedResumeData | None = None
    resume_analysis: ResumeAnalysisResponse | None = None
    job_fit: JobFitResponse | None = None
    candidate_profile_id: str = Field(default="")
    job_fit_report_id: str = Field(default="")
    target_role: str = Field(default="", max_length=180)
    company: str = Field(default="", max_length=180)
    mode: Literal["resume_refresh", "job_targeted"] = "resume_refresh"


class ResumeRefreshPreviewRequest(BaseModel):
    parsed_resume: ParsedResumeData
    resume_analysis: ResumeAnalysisResponse | None = None
    target_role: str = Field(default="", max_length=180)


class ResumeRefreshPreviewResponse(BaseModel):
    lead_role: str = Field(default="")
    summary_guide: str = Field(default="")
    key_skills: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    focus_experiences: list[str] = Field(default_factory=list)
    missing_prompts: list[str] = Field(default_factory=list)
    generated_with_ai: bool = False


class TailoredResumeArtifactResponse(BaseModel):
    request_id: str
    used_ai: bool
    pdf_generation_mode: str
    expires_in_seconds: int
    pdf_url: str
    docx_url: str
    pptx_url: str
    generated_file_ids: dict[str, str] = Field(default_factory=dict)
    persistence_status: str = Field(default="")
    headline: str = Field(default="")
    summary: str = Field(default="")
    target_role: str = Field(default="")
    company: str = Field(default="")
    ats_report: dict | None = None


class JobReportRow(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=180)
    job_title: str = Field(..., min_length=1, max_length=220)
    job_link: str = Field(..., min_length=4, max_length=1000)
    career_page: str = Field(default="", max_length=1000)
    location: str = Field(default="", max_length=180)
    source: str = Field(default="", max_length=80)
    work_mode: str = Field(default="", max_length=80)
    experience: str = Field(default="", max_length=120)
    salary: str = Field(default="", max_length=180)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    posted_date: str = Field(default="", max_length=120)
    last_verified: str = Field(default="", max_length=120)
    resume_match_score: int = Field(default=0, ge=0, le=100)
    match_reasons: list[str] = Field(default_factory=list)
    missing_requirements: list[str] = Field(default_factory=list)
    application_status: str = Field(default="Ready for manual apply", max_length=120)
    applied: bool = False
    selected: bool = True
    notes: str = Field(default="", max_length=1000)


class JobReportRequest(BaseModel):
    rows: list[JobReportRow] = Field(default_factory=list)
    report_name: str = Field(default="job_agent_tracker", max_length=120)


class FileExportResponse(BaseModel):
    request_id: str
    expires_in_seconds: int
    file_url: str
    file_name: str
    generated_file_ids: dict[str, str] = Field(default_factory=dict)
    persistence_status: str = Field(default="")


class CandidateProfileSaveRequest(BaseModel):
    resume_upload_id: str = Field(default="")
    parsed_resume: ParsedResumeData
    resume_analysis: ResumeAnalysisResponse


class CandidateProfileSaveResponse(BaseModel):
    candidate_profile_id: str = Field(default="")
    message: str = Field(default="Candidate profile saved")
    persistence_status: str = Field(default="")


class TrackerRowUpdateRequest(BaseModel):
    application_status: str | None = Field(default=None, max_length=120)
    applied: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)


class TrackerRowResponse(BaseModel):
    id: str
    company_name: str
    job_title: str
    job_link: str
    location: str = Field(default="")
    source: str = Field(default="")
    application_status: str = Field(default="Ready for manual apply")
    applied: bool = False
    selected: bool = True
    notes: str = Field(default="")
    created_at: str = Field(default="")
    updated_at: str = Field(default="")


class JobAgentStateResponse(BaseModel):
    candidate_profile: dict | None = None
    latest_resume_upload: dict | None = None
    latest_job_fit: dict | None = None
    tracker_rows: list[TrackerRowResponse] = Field(default_factory=list)
    generated_files: list[dict] = Field(default_factory=list)
    workflow: dict | None = None
    persistence_status: str = Field(default="")


# Canonical resume workflow models.  ParsedResumeData remains the rendering
# contract; these models add provenance, decisions and validation around it.
class ResumeFieldEvidence(BaseModel):
    field_path: str = Field(..., min_length=1, max_length=180)
    value: str = Field(default="", max_length=4000)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source_text: str = Field(default="", max_length=4000)
    verified: bool = False
    extraction_method: Literal["ai_parser", "ai_vision", "basic_parser", "user_confirmed"] = "basic_parser"
    required: bool = False


class ResumeProfileAnalysis(BaseModel):
    current_role: str = Field(default="", max_length=180)
    experience_level: str = Field(default="", max_length=120)
    recommended_roles: list[str] = Field(default_factory=list)
    strongest_evidence: list[str] = Field(default_factory=list)


class ResumeIngestResponse(BaseModel):
    workflow_id: str = Field(default="")
    resume_upload_id: str = Field(default="")
    candidate_profile_id: str = Field(default="")
    filename: str
    source_type: str
    extraction_quality: float = Field(ge=0.0, le=1.0)
    extraction_method: str
    ai_available: bool
    parsed_resume: ParsedResumeData
    evidence_fields: list[ResumeFieldEvidence] = Field(default_factory=list)
    profile_analysis: ResumeProfileAnalysis = Field(default_factory=ResumeProfileAnalysis)
    warnings: list[str] = Field(default_factory=list)
    persistence_status: str = Field(default="")


class ResumeVerificationRequest(BaseModel):
    workflow_id: str = Field(default="")
    resume_upload_id: str = Field(default="")
    candidate_profile_id: str = Field(default="")
    verified_resume: ParsedResumeData
    evidence_fields: list[ResumeFieldEvidence] = Field(default_factory=list)


class ResumeVerificationResponse(BaseModel):
    workflow_id: str = Field(default="")
    verified_resume: ParsedResumeData
    evidence_fields: list[ResumeFieldEvidence] = Field(default_factory=list)
    unresolved_required_fields: list[str] = Field(default_factory=list)
    can_continue: bool = False
    persistence_status: str = Field(default="")


class ResumeOptimizationTarget(BaseModel):
    mode: Literal["general", "specific_job"] = "general"
    target_role: str = Field(default="", max_length=180)
    experience_level: str = Field(default="", max_length=120)
    preferred_industry: str = Field(default="", max_length=180)
    job_description: str = Field(default="", max_length=50000)
    job_url: str = Field(default="", max_length=1000)
    target_company: str = Field(default="", max_length=180)
    target_job_title: str = Field(default="", max_length=180)


class JobRequirementAnalysis(BaseModel):
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    experience_requirements: list[str] = Field(default_factory=list)
    education_requirements: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    role_seniority: str = Field(default="")


class ResumeChangeSuggestion(BaseModel):
    change_id: str = Field(..., min_length=1, max_length=100)
    section: Literal["headline", "summary", "skills", "experience", "projects", "section_order", "missing_information"]
    field_path: str = Field(..., min_length=1, max_length=180)
    before: str | list[str] | None = None
    after: str | list[str] | None = None
    reason: str = Field(..., min_length=3, max_length=1000)
    evidence: list[str] = Field(default_factory=list)
    job_requirement: str = Field(default="", max_length=500)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    requires_user_input: bool = False
    user_question: str = Field(default="", max_length=500)
    status: Literal["pending", "accepted", "edited", "rejected"] = "pending"


class ResumeSuggestionRequest(BaseModel):
    workflow_id: str = Field(default="")
    verified_resume: ParsedResumeData
    evidence_fields: list[ResumeFieldEvidence] = Field(default_factory=list)
    target: ResumeOptimizationTarget


class ResumeSuggestionResponse(BaseModel):
    workflow_id: str = Field(default="")
    ai_available: bool
    requirements: JobRequirementAnalysis = Field(default_factory=JobRequirementAnalysis)
    suggestions: list[ResumeChangeSuggestion] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    message: str = Field(default="")
    persistence_status: str = Field(default="")


class ResumeSuggestionDecision(BaseModel):
    change_id: str
    status: Literal["accepted", "edited", "rejected"]
    edited_after: str | list[str] | None = None


class ResumeScoreCategory(BaseModel):
    key: str
    label: str
    score: int = Field(ge=0)
    maximum: int = Field(gt=0)
    explanation: str


class ResumeValidationReport(BaseModel):
    factual_status: Literal["passed", "needs_review", "blocked"] = "needs_review"
    unsupported_claims: list[str] = Field(default_factory=list)
    ats_warnings: list[str] = Field(default_factory=list)
    content_warnings: list[str] = Field(default_factory=list)
    score: int = Field(default=0, ge=0, le=100)
    categories: list[ResumeScoreCategory] = Field(default_factory=list)
    job_match_score: int | None = Field(default=None, ge=0, le=100)


class ResumeFinalizeRequest(BaseModel):
    workflow_id: str = Field(default="")
    verified_resume: ParsedResumeData
    suggestions: list[ResumeChangeSuggestion] = Field(default_factory=list)
    decisions: list[ResumeSuggestionDecision] = Field(default_factory=list)
    target: ResumeOptimizationTarget


class ResumeFinalizeResponse(BaseModel):
    workflow_id: str = Field(default="")
    final_resume: ParsedResumeData
    approved_change_ids: list[str] = Field(default_factory=list)
    validation: ResumeValidationReport
    can_generate: bool = False
    persistence_status: str = Field(default="")
