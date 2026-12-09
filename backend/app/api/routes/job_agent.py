from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from threading import Lock

from fastapi import APIRouter, BackgroundTasks, Depends, File, Header, HTTPException, Query, Response, UploadFile

from backend.app.core.config import Settings, get_settings
from backend.app.models.job_agent import (
    CandidateProfileSaveRequest,
    CandidateProfileSaveResponse,
    FileExportResponse,
    JobApplicationRequest,
    JobApplicationResponse,
    JobAgentStateResponse,
    JobFitRequest,
    JobFitResponse,
    JobPosting,
    JobReportRequest,
    JobSearchResponse,
    ResumeAnalysisResponse,
    ResumeFinalizeRequest,
    ResumeFinalizeResponse,
    ResumeIngestResponse,
    ResumeRefreshPreviewRequest,
    ResumeRefreshPreviewResponse,
    ResumeSuggestionRequest,
    ResumeSuggestionResponse,
    ResumeVerificationRequest,
    ResumeVerificationResponse,
    TailoredResumeArtifactResponse,
    TailoredResumeExportRequest,
    TrackerRowResponse,
    TrackerRowUpdateRequest,
    VerifiedJobSearchRequest,
)
from backend.app.services.auth_service import AuthenticatedUser, get_current_user
from backend.app.services.file_store import EphemeralFileStore
from backend.app.services.job_agent import JobAgentService
from backend.app.services.job_agent_persistence import JobAgentRepository
from backend.app.services.job_agent_storage import JobAgentStorage, JobAgentStorageResult
from backend.app.services.job_source_refresh import JobSourceRefreshService
from backend.app.services.company_source_catalog import import_company_source_catalog
from backend.app.services.resume_workflow import ResumeWorkflowService
from backend.app.services.ats_verifier import verify_ats_pdf

logger = logging.getLogger(__name__)

router = APIRouter(tags=["job-agent"])
public_router = APIRouter(tags=["job-agent"])
_daily_delivery_lock = Lock()
_in_memory_daily_deliveries: dict[tuple[int, str], list[dict]] = {}
_in_memory_applied_jobs: dict[int, set[str]] = {}


def _get_service(settings: Settings = Depends(get_settings)) -> JobAgentService:
    return JobAgentService(settings)


def _get_repository(settings: Settings = Depends(get_settings)) -> JobAgentRepository:
    return JobAgentRepository(settings)


def _get_workflow_service(settings: Settings = Depends(get_settings)) -> ResumeWorkflowService:
    return ResumeWorkflowService(settings)


job_agent_file_store = EphemeralFileStore(ttl_seconds=get_settings().job_agent_signed_url_ttl_seconds)


def _get_storage(settings: Settings = Depends(get_settings)) -> JobAgentStorage:
    return JobAgentStorage(settings, job_agent_file_store)


@router.post("/job-agent/ingest-resume", response_model=ResumeIngestResponse)
async def ingest_resume(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ResumeWorkflowService = Depends(_get_workflow_service),
    repository: JobAgentRepository = Depends(_get_repository),
    storage: JobAgentStorage = Depends(_get_storage),
) -> ResumeIngestResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Please upload a resume file.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    try:
        result = service.ingest(file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Canonical resume ingestion failed: %s", exc)
        raise HTTPException(status_code=500, detail="Resume extraction failed. Upload a clearer PDF, DOCX, TXT or image file.") from exc

    result.persistence_status = "disabled"
    storage_result: JobAgentStorageResult | None = None
    if storage.enabled:
        try:
            storage_result = storage.upload_bytes(
                current_user.id, file.filename, file.content_type or "application/octet-stream", content
            )
        except Exception as exc:
            logger.exception("Canonical resume storage failed: %s", exc)
    if repository.enabled:
        try:
            upload = repository.create_resume_upload(
                user_id=current_user.id,
                filename=file.filename,
                content=content,
                extracted_text=service.extract_text_for_storage(file.filename, content),
                analysis=result,
                storage_bucket=storage_result.bucket if storage_result and storage_result.persisted else None,
                storage_path=storage_result.path if storage_result and storage_result.persisted else None,
            )
            result.resume_upload_id = str(upload["id"])
            profile = repository.upsert_candidate_profile(
                user_id=current_user.id,
                resume_upload_id=result.resume_upload_id,
                parsed_resume=result.parsed_resume,
                analysis={
                    "name": result.parsed_resume.name,
                    "current_role": result.profile_analysis.current_role,
                    "recommended_roles": result.profile_analysis.recommended_roles,
                    "skills": result.parsed_resume.skills,
                    "resume_score": 0,
                },
            )
            result.candidate_profile_id = str(profile["id"])
            repository.save_workflow_state(
                current_user.id,
                result.workflow_id,
                "verify",
                result,
                result.resume_upload_id,
                result.candidate_profile_id,
            )
            result.persistence_status = "saved"
        except Exception as exc:
            result.persistence_status = "failed"
            logger.exception("Canonical resume workflow persistence failed: %s", exc)
    return result


@router.post("/job-agent/verify-resume", response_model=ResumeVerificationResponse)
def verify_resume(
    payload: ResumeVerificationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ResumeWorkflowService = Depends(_get_workflow_service),
    repository: JobAgentRepository = Depends(_get_repository),
) -> ResumeVerificationResponse:
    result = service.verify(payload)
    result.persistence_status = "disabled"
    if repository.enabled:
        try:
            profile = repository.upsert_candidate_profile(
                current_user.id,
                payload.resume_upload_id,
                result.verified_resume,
                {
                    "name": result.verified_resume.name,
                    "current_role": result.verified_resume.title,
                    "recommended_roles": [result.verified_resume.title] if result.verified_resume.title else [],
                    "skills": result.verified_resume.skills,
                    "resume_score": 0,
                },
            )
            repository.save_workflow_state(
                current_user.id,
                payload.workflow_id,
                "target" if result.can_continue else "verify",
                result,
                payload.resume_upload_id,
                str(profile["id"]),
            )
            result.persistence_status = "saved"
        except Exception as exc:
            result.persistence_status = "failed"
            logger.exception("Verified resume persistence failed: %s", exc)
    return result


@router.post("/job-agent/generate-suggestions", response_model=ResumeSuggestionResponse)
def generate_resume_suggestions(
    payload: ResumeSuggestionRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ResumeWorkflowService = Depends(_get_workflow_service),
    repository: JobAgentRepository = Depends(_get_repository),
) -> ResumeSuggestionResponse:
    result = service.suggest(payload)
    result.persistence_status = "disabled"
    if repository.enabled:
        try:
            repository.save_workflow_state(current_user.id, payload.workflow_id, "review", {
                "request": payload,
                "response": result,
            })
            result.persistence_status = "saved"
        except Exception as exc:
            result.persistence_status = "failed"
            logger.exception("Resume suggestions persistence failed: %s", exc)
    return result


@router.post("/job-agent/finalize-resume", response_model=ResumeFinalizeResponse)
def finalize_resume(
    payload: ResumeFinalizeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ResumeWorkflowService = Depends(_get_workflow_service),
    repository: JobAgentRepository = Depends(_get_repository),
) -> ResumeFinalizeResponse:
    result = service.finalize(payload)
    result.persistence_status = "disabled"
    if repository.enabled:
        try:
            repository.save_workflow_state(current_user.id, payload.workflow_id, "generate", {
                "request": payload,
                "response": result,
            })
            result.persistence_status = "saved"
        except Exception as exc:
            result.persistence_status = "failed"
            logger.exception("Final resume persistence failed: %s", exc)
    return result


@router.post("/job-agent/analyze-resume", response_model=ResumeAnalysisResponse)
async def analyze_resume(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: JobAgentService = Depends(_get_service),
    repository: JobAgentRepository = Depends(_get_repository),
    storage: JobAgentStorage = Depends(_get_storage),
) -> ResumeAnalysisResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Please upload a resume file.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    try:
        analysis, extracted_text = service.analyze_resume_with_text(file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Resume analysis failed. Please try again.") from exc

    persistence_status = "disabled"
    storage_result: JobAgentStorageResult | None = None
    storage_failed = False
    if storage.enabled:
        try:
            storage_result = storage.upload_bytes(
                current_user.id,
                file.filename,
                file.content_type or "application/octet-stream",
                content,
            )
        except Exception as exc:
            storage_failed = True
            logger.exception("AI Job Agent resume upload storage failed: %s", exc)

    if repository.enabled:
        try:
            row = repository.create_resume_upload(
                user_id=current_user.id,
                filename=file.filename,
                content=content,
                extracted_text=extracted_text,
                analysis=analysis,
                storage_bucket=storage_result.bucket if storage_result and storage_result.persisted else None,
                storage_path=storage_result.path if storage_result and storage_result.persisted else None,
            )
            analysis.resume_upload_id = str(row["id"])
            persistence_status = "failed" if storage_failed else "saved"
        except Exception as exc:
            persistence_status = "failed"
            logger.exception("AI Job Agent resume upload metadata persistence failed: %s", exc)

    analysis.persistence_status = persistence_status
    return analysis


@router.post("/job-agent/candidate-profile", response_model=CandidateProfileSaveResponse)
def save_candidate_profile(
    payload: CandidateProfileSaveRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    repository: JobAgentRepository = Depends(_get_repository),
) -> CandidateProfileSaveResponse:
    if not repository.enabled:
        return CandidateProfileSaveResponse(
            candidate_profile_id="",
            message="AI Job Agent persistence is disabled",
            persistence_status="disabled",
        )
    try:
        row = repository.upsert_candidate_profile(
            user_id=current_user.id,
            resume_upload_id=payload.resume_upload_id,
            parsed_resume=payload.parsed_resume,
            analysis=payload.resume_analysis,
        )
        return CandidateProfileSaveResponse(
            candidate_profile_id=str(row["id"]),
            message="Candidate profile saved",
            persistence_status="saved",
        )
    except Exception as exc:
        logger.exception("AI Job Agent candidate profile persistence failed: %s", exc)
        return CandidateProfileSaveResponse(
            candidate_profile_id="",
            message="Candidate profile could not be saved",
            persistence_status="failed",
        )


@router.get("/job-agent/search-jobs", response_model=JobSearchResponse)
def search_jobs(
    role: str,
    location: str = "",
    experience: str = "",
    salary_range: str = "",
    company_category: str = "",
    resume_title: str = "",
    resume_skills: str = "",
    work_mode: str = "",
    job_type: str = "",
    date_posted: str = "",
    preferred_portals: str = "",
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: JobAgentService = Depends(_get_service),
    repository: JobAgentRepository = Depends(_get_repository),
) -> JobSearchResponse:
    role = role.strip()
    if not role:
        raise HTTPException(status_code=400, detail="Please provide a job role to search.")
    if len(role) > 120:
        raise HTTPException(status_code=400, detail="Role name is too long.")

    result = service.search_jobs(
        role=role,
        location=location.strip(),
        experience=experience.strip(),
        salary_range=salary_range.strip(),
        company_category=company_category.strip(),
        resume_title=resume_title.strip(),
        resume_skills=[item.strip() for item in resume_skills.split(",") if item.strip()],
        work_mode=work_mode.strip(),
        job_type=job_type.strip(),
        date_posted=date_posted.strip(),
        preferred_portals=[item.strip() for item in preferred_portals.split(",") if item.strip()],
    )
    _apply_daily_delivery_limit(result, current_user.id, repository)
    _save_verified_search_results(result, current_user.id, repository)
    return result


@router.post("/job-agent/search-jobs", response_model=JobSearchResponse)
def search_verified_jobs(
    payload: VerifiedJobSearchRequest,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: JobAgentService = Depends(_get_service),
    repository: JobAgentRepository = Depends(_get_repository),
) -> JobSearchResponse:
    cached_jobs: list[JobPosting] = []
    if repository.enabled:
        try:
            cached_jobs = [
                JobPosting(**item)
                for item in repository.search_verified_jobs(
                    payload.role,
                    payload.location,
                    service.settings.job_discovery_stale_hours,
                    limit=20,
                )
            ]
            cached_jobs = service.filter_jobs_by_experience(cached_jobs, payload.experience)
        except Exception as exc:
            logger.exception("Verified job cache lookup failed; continuing with live discovery: %s", exc)

    if len(cached_jobs) >= 10:
        cached_jobs = service._apply_evidence_matching(cached_jobs, payload.parsed_resume)
        base = service.search_jobs(
            role=payload.role,
            location=payload.location,
            experience=payload.experience,
            salary_range=payload.salary_range,
            serpapi_key="",
            limit=20,
        )
        base.jobs = cached_jobs
        base.total = len(cached_jobs)
        base.verified_count = len(cached_jobs)
        base.message = "Showing recently verified jobs from the local job database. Live discovery was not needed."
        _apply_daily_delivery_limit(base, current_user.id, repository)
        _save_verified_search_results(base, current_user.id, repository)
        return base

    result = service.search_jobs(
        role=payload.role.strip(),
        location=payload.location.strip(),
        experience=payload.experience.strip(),
        salary_range=payload.salary_range.strip(),
        company_category=payload.company_category.strip(),
        resume_title=payload.parsed_resume.title,
        resume_skills=payload.parsed_resume.skills,
        work_mode=payload.work_mode.strip(),
        job_type=payload.job_type.strip(),
        date_posted=payload.date_posted.strip(),
        preferred_portals=payload.preferred_portals,
        limit=20,
        parsed_resume=payload.parsed_resume,
    )
    if cached_jobs:
        known = {job.url for job in result.jobs}
        result.jobs.extend(job for job in cached_jobs if job.url not in known)
        result.jobs = service._apply_evidence_matching(result.jobs, payload.parsed_resume)[:20]
        result.total = len(result.jobs)
        result.verified_count = len(result.jobs)
        if not result.message or not result.jobs:
            result.message = "Live discovery was unavailable; showing stored verified jobs."
    if repository.enabled:
        # The response is not delayed by catalog warming. Claimed source rows
        # prevent concurrent searches from refreshing the same ATS boards.
        background_tasks.add_task(JobSourceRefreshService(repository).refresh_due_sources, 5)
    _apply_daily_delivery_limit(result, current_user.id, repository)
    _save_verified_search_results(result, current_user.id, repository)
    return result


def _apply_daily_delivery_limit(
    result: JobSearchResponse,
    user_id: int,
    repository: JobAgentRepository,
) -> None:
    used_persistent_allocation = False
    delivered_today = 0
    if repository.enabled:
        try:
            snapshots, delivered_today = repository.allocate_daily_jobs(
                user_id, result.jobs, daily_limit=10
            )
            result.jobs = [JobPosting(**snapshot) for snapshot in snapshots]
            used_persistent_allocation = True
        except Exception as exc:
            logger.exception("Daily job delivery allocation failed; applying request-level limit: %s", exc)
    if not used_persistent_allocation:
        key = (user_id, datetime.now(timezone.utc).date().isoformat())
        with _daily_delivery_lock:
            snapshots = _in_memory_daily_deliveries.setdefault(key, [])
            applied_urls = _in_memory_applied_jobs.get(user_id, set())
            selected = []
            selected_urls: set[str] = set()
            for job in result.jobs:
                if len(selected) >= 10:
                    break
                if (
                    job.verification_status in {"verified_active", "recently_active"}
                    and job.url not in applied_urls
                    and job.url not in selected_urls
                ):
                    snapshot = job.model_dump(mode="json")
                    if not any(str(item.get("url") or "") == job.url for item in snapshots):
                        snapshots.append(snapshot)
                    selected.append(snapshot)
                    selected_urls.add(job.url)
            delivered_today = len(selected)
            result.jobs = [JobPosting(**snapshot) for snapshot in selected[:10]]
    result.total = len(result.jobs)
    result.verified_count = len(result.jobs)
    result.delivered_today = delivered_today
    if result.jobs:
        result.message = f"{result.message} Current delivery: {delivered_today}/10 jobs."


def _save_verified_search_results(
    result: JobSearchResponse,
    user_id: int,
    repository: JobAgentRepository,
) -> None:
    if not result.verified_count or not repository.enabled:
        return
    try:
        repository.upsert_discovered_jobs(user_id, result.jobs)
        repository.upsert_tracker_rows(
            user_id,
            [
                {
                    **job.model_dump(mode="json"),
                    "application_status": "Verified active - ready to apply",
                    "selected": True,
                    "notes": (
                        f"{job.resume_match_score}% resume match. "
                        f"{job.verification_reason}. {job.description[:500]}"
                    ),
                }
                for job in result.jobs
                if job.verification_status == "verified_active"
            ],
        )
        result.persistence_status = "saved"
    except Exception as exc:
        result.persistence_status = "failed"
        logger.exception("Verified job auto-save failed: %s", exc)


@router.post("/job-agent/reset")
def reset_job_agent(
    current_user: AuthenticatedUser = Depends(get_current_user),
    repository: JobAgentRepository = Depends(_get_repository),
) -> dict[str, int | str]:
    with _daily_delivery_lock:
        _in_memory_applied_jobs.pop(current_user.id, None)
        for key in [key for key in _in_memory_daily_deliveries if key[0] == current_user.id]:
            _in_memory_daily_deliveries.pop(key, None)
    if not repository.enabled:
        return {"status": "reset", "persistence": "disabled"}
    try:
        return {"status": "reset", "persistence": "saved", **repository.reset_user_workflow(current_user.id)}
    except Exception as exc:
        logger.exception("AI Job Agent reset failed: %s", exc)
        raise HTTPException(status_code=500, detail="The server-side Job Agent state could not be reset.") from exc


@router.post("/job-agent/mark-applied", response_model=JobApplicationResponse)
def mark_job_applied(
    payload: JobApplicationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    repository: JobAgentRepository = Depends(_get_repository),
) -> JobApplicationResponse:
    job_url = payload.job_url.strip()
    with _daily_delivery_lock:
        _in_memory_applied_jobs.setdefault(current_user.id, set()).add(job_url)
    if not repository.enabled:
        return JobApplicationResponse(job_url=job_url, persistence_status="disabled")
    try:
        row = repository.mark_job_applied(current_user.id, job_url)
        if row is None:
            raise HTTPException(status_code=404, detail="This job is not in your tracker.")
        return JobApplicationResponse(job_url=job_url, persistence_status="saved")
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Mark job applied failed: %s", exc)
        raise HTTPException(status_code=500, detail="Could not save the applied status.") from exc


@public_router.post("/job-agent/maintenance/refresh-sources")
def refresh_company_sources(
    limit: int = Query(default=50, ge=1, le=200),
    x_job_refresh_token: str = Header(default=""),
    settings: Settings = Depends(get_settings),
    repository: JobAgentRepository = Depends(_get_repository),
) -> dict[str, int]:
    if not settings.job_discovery_refresh_token or x_job_refresh_token != settings.job_discovery_refresh_token:
        raise HTTPException(status_code=403, detail="Invalid job refresh token.")
    if not repository.enabled:
        raise HTTPException(status_code=503, detail="Job discovery persistence is disabled.")
    return JobSourceRefreshService(repository).refresh_due_sources(limit=limit)


@public_router.post("/job-agent/maintenance/import-source-catalog")
def import_source_catalog(
    x_job_refresh_token: str = Header(default=""),
    settings: Settings = Depends(get_settings),
    repository: JobAgentRepository = Depends(_get_repository),
) -> dict[str, int]:
    if not settings.job_discovery_refresh_token or x_job_refresh_token != settings.job_discovery_refresh_token:
        raise HTTPException(status_code=403, detail="Invalid job refresh token.")
    if not repository.enabled:
        raise HTTPException(status_code=503, detail="Job discovery persistence is disabled.")
    try:
        return import_company_source_catalog(repository)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail="The bundled company source catalog is unavailable.") from exc


@public_router.get("/job-agent/maintenance/source-stats")
def company_source_stats(
    x_job_refresh_token: str = Header(default=""),
    settings: Settings = Depends(get_settings),
    repository: JobAgentRepository = Depends(_get_repository),
) -> dict[str, int]:
    if not settings.job_discovery_refresh_token or x_job_refresh_token != settings.job_discovery_refresh_token:
        raise HTTPException(status_code=403, detail="Invalid job refresh token.")
    if not repository.enabled:
        raise HTTPException(status_code=503, detail="Job discovery persistence is disabled.")
    return repository.company_source_stats()


@router.post("/job-agent/analyze-job-fit", response_model=JobFitResponse)
def analyze_job_fit(
    payload: JobFitRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: JobAgentService = Depends(_get_service),
    repository: JobAgentRepository = Depends(_get_repository),
) -> JobFitResponse:
    if not payload.job_description.strip() and not payload.job_url.strip():
        raise HTTPException(status_code=400, detail="Provide a public job URL or paste the job description text.")
    try:
        response = service.analyze_job_fit(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Job-fit analysis failed. Please try again.") from exc

    response.persistence_status = "disabled"
    if repository.enabled:
        try:
            row = repository.create_job_fit_report(
                user_id=current_user.id,
                payload=payload,
                response=response,
                candidate_profile_id=payload.candidate_profile_id,
                resume_upload_id=payload.resume_upload_id,
            )
            response.job_fit_report_id = str(row["id"])
            response.persistence_status = "saved"
        except Exception as exc:
            response.persistence_status = "failed"
            logger.exception("AI Job Agent job-fit persistence failed: %s", exc)
    return response


@router.post("/job-agent/resume-refresh-preview", response_model=ResumeRefreshPreviewResponse)
def build_resume_refresh_preview(
    payload: ResumeRefreshPreviewRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    service: JobAgentService = Depends(_get_service),
) -> ResumeRefreshPreviewResponse:
    try:
        return service.build_resume_refresh_preview(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Could not build resume refresh suggestions. Please try again.") from exc


@router.post("/job-agent/export-tailored-resume", response_model=TailoredResumeArtifactResponse)
def export_tailored_resume(
    payload: TailoredResumeExportRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: JobAgentService = Depends(_get_service),
    settings: Settings = Depends(get_settings),
    repository: JobAgentRepository = Depends(_get_repository),
    storage: JobAgentStorage = Depends(_get_storage),
) -> TailoredResumeArtifactResponse:
    try:
        artifacts, resume_request = service.export_tailored_resume(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Tailored resume generation failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="Resume files could not be rendered. Check the backend log for the exact renderer error and try again.",
        ) from exc

    request_id = uuid.uuid4().hex
    request_json = payload.model_dump(mode="json")
    generated_file_ids: dict[str, str] = {}
    storage_failed = False
    persistence_failed = False
    storage_results: dict[str, JobAgentStorageResult] = {}

    artifact_specs = {
        "pdf": ("tailored_resume_pdf", f"{artifacts.filename_stem}.pdf", "application/pdf", artifacts.pdf_bytes),
        "docx": (
            "tailored_resume_docx",
            f"{artifacts.filename_stem}.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            artifacts.docx_bytes,
        ),
        "pptx": (
            "tailored_resume_pptx",
            f"{artifacts.filename_stem}.pptx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            artifacts.pptx_bytes,
        ),
    }

    for key, (_, filename, media_type, content) in artifact_specs.items():
        try:
            storage_results[key] = storage.store_download(current_user.id, filename, media_type, content)
        except Exception as exc:
            storage_failed = True
            logger.exception("AI Job Agent generated resume storage failed: %s", exc)
            storage_results[key] = _store_ephemeral_download(settings, filename, media_type, content)

    if repository.enabled:
        for key, (file_kind, filename, media_type, content) in artifact_specs.items():
            result = storage_results[key]
            if not result.persisted:
                continue
            try:
                row = repository.create_generated_file(
                    user_id=current_user.id,
                    file_kind=file_kind,
                    filename=filename,
                    media_type=media_type,
                    bytes_or_size=content,
                    storage_path=result.path,
                    storage_bucket=result.bucket,
                    metadata={
                        "request_id": request_id,
                        "mode": payload.mode,
                        "target_role": payload.target_role,
                        "company": payload.company,
                    },
                    request_json=request_json,
                    candidate_profile_id=payload.candidate_profile_id,
                    job_fit_report_id=payload.job_fit_report_id,
                )
                generated_file_ids[key] = str(row["id"])
            except Exception as exc:
                persistence_failed = True
                logger.exception("AI Job Agent generated file metadata persistence failed: %s", exc)

    return TailoredResumeArtifactResponse(
        request_id=request_id,
        used_ai=artifacts.used_ai,
        pdf_generation_mode=artifacts.pdf_generation_mode,
        expires_in_seconds=settings.job_agent_signed_url_ttl_seconds,
        pdf_url=storage_results["pdf"].url,
        docx_url=storage_results["docx"].url,
        pptx_url=storage_results["pptx"].url,
        generated_file_ids=generated_file_ids,
        persistence_status=_combined_persistence_status(
            repository_enabled=repository.enabled,
            storage_enabled=storage.enabled,
            storage_failed=storage_failed,
            persistence_failed=persistence_failed,
            expected_ids={"pdf", "docx", "pptx"},
            generated_file_ids=generated_file_ids,
        ),
        headline=resume_request.title,
        summary=resume_request.summary,
        target_role=payload.target_role or (payload.job_fit.role_title if payload.job_fit else resume_request.title),
        company=payload.company or (payload.job_fit.company if payload.job_fit else ""),
        ats_report=verify_ats_pdf(artifacts.pdf_bytes, resume_request, settings.ats_min_score),
    )


@router.post("/job-agent/export-job-report", response_model=FileExportResponse)
def export_job_report(
    payload: JobReportRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: JobAgentService = Depends(_get_service),
    settings: Settings = Depends(get_settings),
    repository: JobAgentRepository = Depends(_get_repository),
    storage: JobAgentStorage = Depends(_get_storage),
) -> FileExportResponse:
    if not payload.rows:
        raise HTTPException(status_code=400, detail="Select at least one job before exporting the report.")

    tracker_failed = False
    if repository.enabled:
        try:
            repository.upsert_tracker_rows(current_user.id, payload.rows)
        except Exception as exc:
            tracker_failed = True
            logger.exception("AI Job Agent tracker row persistence failed: %s", exc)

    try:
        xlsx_bytes = service.build_job_report_xlsx(payload.rows)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Could not build the job report.") from exc

    safe_name = payload.report_name.strip() or "job_agent_tracker"
    filename = f"{safe_name}.xlsx"
    storage_failed = False
    try:
        storage_result = storage.store_download(
            current_user.id,
            filename,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            xlsx_bytes,
        )
    except Exception as exc:
        storage_failed = True
        logger.exception("AI Job Agent tracker CSV storage failed: %s", exc)
        storage_result = _store_ephemeral_download(
            settings,
            filename,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            xlsx_bytes,
        )

    generated_file_ids: dict[str, str] = {}
    file_metadata_failed = False
    if repository.enabled and storage_result.persisted:
        try:
            row = repository.create_generated_file(
                user_id=current_user.id,
                file_kind="tracker_xlsx",
                filename=filename,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                bytes_or_size=xlsx_bytes,
                storage_path=storage_result.path,
                storage_bucket=storage_result.bucket,
                metadata={"report_name": safe_name, "row_count": len(payload.rows)},
                request_json=payload.model_dump(mode="json"),
            )
            generated_file_ids["xlsx"] = str(row["id"])
        except Exception as exc:
            file_metadata_failed = True
            logger.exception("AI Job Agent tracker CSV metadata persistence failed: %s", exc)

    return FileExportResponse(
        request_id=uuid.uuid4().hex,
        expires_in_seconds=settings.job_agent_signed_url_ttl_seconds,
        file_url=storage_result.url,
        file_name=filename,
        generated_file_ids=generated_file_ids,
        persistence_status=_combined_persistence_status(
            repository_enabled=repository.enabled,
            storage_enabled=storage.enabled,
            storage_failed=storage_failed,
            persistence_failed=tracker_failed or file_metadata_failed,
            expected_ids={"xlsx"},
            generated_file_ids=generated_file_ids,
        ),
    )


@router.post("/job-agent/export-job-report-csv")
def export_job_report_csv(
    payload: JobReportRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    service: JobAgentService = Depends(_get_service),
) -> Response:
    if not payload.rows:
        raise HTTPException(status_code=400, detail="Select at least one job before exporting the report.")
    content = service.build_job_report_csv(payload.rows)
    safe_name = payload.report_name.strip() or "job_agent_tracker"
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.csv"'},
    )


@router.get("/job-agent/state", response_model=JobAgentStateResponse)
def get_job_agent_state(
    current_user: AuthenticatedUser = Depends(get_current_user),
    repository: JobAgentRepository = Depends(_get_repository),
    storage: JobAgentStorage = Depends(_get_storage),
) -> JobAgentStateResponse:
    if not repository.enabled:
        return JobAgentStateResponse(persistence_status="disabled")
    try:
        state = repository.get_latest_state(current_user.id)
        return JobAgentStateResponse(
            candidate_profile=state["candidate_profile"],
            latest_resume_upload=state["latest_resume_upload"],
            latest_job_fit=state["latest_job_fit"],
            tracker_rows=state["tracker_rows"] or [],
            generated_files=_with_signed_urls(storage, state["generated_files"] or []),
            workflow=state.get("workflow"),
            persistence_status="saved",
        )
    except Exception as exc:
        logger.exception("AI Job Agent state restore failed: %s", exc)
        return JobAgentStateResponse(persistence_status="failed")


@router.get("/job-agent/tracker", response_model=list[TrackerRowResponse])
def list_tracker_rows(
    current_user: AuthenticatedUser = Depends(get_current_user),
    repository: JobAgentRepository = Depends(_get_repository),
) -> list[dict]:
    if not repository.enabled:
        return []
    try:
        return repository.list_tracker_rows(current_user.id)
    except Exception as exc:
        logger.exception("AI Job Agent tracker list failed: %s", exc)
        return []


@router.patch("/job-agent/tracker/{row_id}", response_model=TrackerRowResponse)
def update_tracker_row(
    row_id: str,
    payload: TrackerRowUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    repository: JobAgentRepository = Depends(_get_repository),
) -> dict:
    if not repository.enabled:
        raise HTTPException(status_code=503, detail="AI Job Agent persistence is disabled.")
    try:
        row = repository.update_tracker_row(
            user_id=current_user.id,
            row_id=row_id,
            application_status=payload.application_status,
            applied=payload.applied,
            notes=payload.notes,
        )
    except Exception as exc:
        logger.exception("AI Job Agent tracker update failed: %s", exc)
        raise HTTPException(status_code=500, detail="Could not update tracker row.") from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Tracker row not found.")
    return row


@public_router.get("/job-agent/download/{token}")
def download_generated_file(token: str) -> Response:
    item = job_agent_file_store.pop(token)
    if item is None:
        raise HTTPException(status_code=404, detail="File not found or expired. Generate it again.")

    headers = {"Content-Disposition": f'attachment; filename="{item.filename}"'}
    return Response(content=item.content, media_type=item.media_type, headers=headers)


def _store_ephemeral_download(settings: Settings, filename: str, media_type: str, content: bytes) -> JobAgentStorageResult:
    token = job_agent_file_store.put(filename=filename, media_type=media_type, content=content)
    return JobAgentStorageResult(
        filename=filename,
        media_type=media_type,
        bucket="",
        path="",
        url=f"{settings.api_prefix}/job-agent/download/{token}",
        persisted=False,
        used_fallback=True,
    )


def _combined_persistence_status(
    repository_enabled: bool,
    storage_enabled: bool,
    storage_failed: bool,
    persistence_failed: bool,
    expected_ids: set[str],
    generated_file_ids: dict[str, str],
) -> str:
    if storage_failed or persistence_failed:
        return "failed"
    if not repository_enabled or not storage_enabled:
        return "disabled"
    if expected_ids and expected_ids.issubset(set(generated_file_ids)):
        return "saved"
    return "failed"


def _with_signed_urls(storage: JobAgentStorage, files: list[dict]) -> list[dict]:
    if not storage.enabled:
        return files
    signed_files: list[dict] = []
    for item in files:
        next_item = dict(item)
        path = next_item.get("storage_path")
        if path:
            try:
                next_item["download_url"] = storage.create_signed_url(path)
            except Exception as exc:
                logger.warning("AI Job Agent signed URL refresh failed: %s", exc)
        signed_files.append(next_item)
    return signed_files
