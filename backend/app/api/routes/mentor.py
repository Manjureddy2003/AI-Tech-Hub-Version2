from datetime import datetime
import logging
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.app.core.config import Settings, get_settings
from backend.app.services.mentor_knowledge_service import MentorKnowledgeService
from backend.app.services.mentor_memory_service import MentorMemoryService, PROFILE_DEFAULTS
from backend.app.services.mentor_quality_service import (
    ACTIVE_PROMPT_VERSION,
    MentorQualityService,
)
from backend.app.services.mentor_voice_service import (
    ALLOWED_MENTOR_MODES,
    MentorVoiceSessionError,
    build_mentor_instructions,
    create_realtime_client_secret,
    sanitize_summary_payload,
    sanitize_mentor_profile,
    summarize_mentor_session,
)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/mentor/voice", tags=["mentor voice"])
memory_router = APIRouter(prefix="/mentor", tags=["mentor memory"])

SESSION_PROFILE_FIELDS = (
    "current_level",
    "interest_area",
    "goal",
    "weekly_hours",
    "preferred_language",
    "mentor_style",
)


class MentorVoiceSessionResponse(BaseModel):
    client_secret: str
    agent_instructions: str
    model: str
    voice: str
    expires_in: int
    realtime_url: str
    mentor_mode: str
    mentor_style: str
    preferred_language: str
    session_id: int | None = None
    memory_enabled: bool = False
    knowledge_enabled: bool = False
    knowledge_snippet_count: int = 0
    active_learning_plan_id: int | None = None
    prompt_version: str = ACTIVE_PROMPT_VERSION


class MentorSessionSummaryResponse(BaseModel):
    summary: str
    user_context: dict[str, Any] = Field(default_factory=dict)
    key_points: list[str] = Field(default_factory=list)
    main_confusion_or_need: str = ""
    mentor_guidance: list[str] = Field(default_factory=list)
    next_actions: list[dict[str, Any]] = Field(default_factory=list)
    follow_up_question: str = ""
    recommended_next_session_mode: str = "senior_mentor"
    confidence: str = "low"
    disabled: bool | None = None
    error: str | None = None
    saved: bool | None = None
    session_id: int | None = None
    created_task_count: int = 0
    created_memory_note_count: int = 0
    warning: str | None = None


class MentorTaskStatusRequest(BaseModel):
    status: str


def _default_profile(settings: Settings) -> dict[str, Any]:
    return {
        "id": None,
        "user_id": settings.mentor_demo_user_id,
        **PROFILE_DEFAULTS,
        "created_at": None,
        "updated_at": None,
        "memory_enabled": False,
    }


def _memory_unavailable_response(settings: Settings) -> dict[str, Any]:
    return {
        "profile": _default_profile(settings),
        "recent_sessions": [],
        "open_tasks": [],
        "memory_notes": [],
        "progress_snapshot": {
            "open_task_count": 0,
            "completed_task_count": 0,
            "recent_completed_tasks": [],
            "recent_proofs": [],
            "recent_checkins": [],
            "blockers": [],
            "next_focus": "",
        },
        "active_learning_plan": None,
        "memory_context_text": "",
        "memory_enabled": False,
    }


def _get_memory_service(settings: Settings) -> MentorMemoryService:
    if not settings.mentor_memory_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor memory is disabled on this server.",
        )
    return MentorMemoryService(settings)


def _is_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def _merge_session_profile(
    saved_profile: dict[str, Any] | None,
    profile_request: dict[str, Any] | None,
) -> dict[str, Any]:
    raw_request = profile_request if isinstance(profile_request, dict) else {}
    merged: dict[str, Any] = {}

    if saved_profile:
        for field in SESSION_PROFILE_FIELDS:
            merged[field] = saved_profile.get(field)
        merged["mentor_mode"] = saved_profile.get("default_mentor_mode")

    for field in SESSION_PROFILE_FIELDS:
        if _is_present(raw_request.get(field)):
            merged[field] = raw_request[field]

    if _is_present(raw_request.get("mentor_mode")):
        merged["mentor_mode"] = raw_request["mentor_mode"]
    elif _is_present(raw_request.get("default_mentor_mode")):
        merged["mentor_mode"] = raw_request["default_mentor_mode"]

    return merged


def _append_memory_context(instructions: str, memory_context_text: str) -> str:
    if not memory_context_text.strip():
        return instructions

    return f"""{instructions}

Relevant mentor memory from previous sessions:
{memory_context_text}

Memory use rules:
- Use this memory to follow up naturally when it helps the current conversation.
- Do not assume the user attends frequently, follows a daily mentor routine, or came only for an accountability check-in.
- Start with what brought the user to this session today. Refer to a previous goal, action, or blocker only when it is relevant to today's concern.
- If prior work is relevant, ask naturally whether anything felt difficult, unclear, slower than expected, or blocked progress. Vary the wording and do not interrogate the user.
- Use the answer to adjust today's guidance. Do not repeat an old plan unchanged or make the user recap irrelevant history.
- If open tasks exist, ask about only one or two relevant tasks, not all of them.
- If the user claims progress, encourage a short proof submission after the session.
- Do not include full transcripts in spoken answers.
- Do not mention sensitive implementation details or secrets.
- If the user changes their current goal, prefer the new goal over old memory.
- Do not claim certainty beyond saved memory."""


def _append_knowledge_context(instructions: str, knowledge_context_text: str) -> str:
    if not knowledge_context_text.strip():
        return instructions

    return f"""{instructions}

Relevant local mentor knowledge:
{knowledge_context_text}

Knowledge use rules:
- Use this knowledge as supporting guidance.
- Do not claim it is complete or official.
- Do not browse the web or fetch external URLs.
- If the user's question goes beyond this knowledge, ask a clarifying question or provide general mentor guidance."""


def _optional_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@memory_router.get("/profile")
async def get_mentor_profile(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_memory_enabled:
        return _default_profile(settings)

    service = _get_memory_service(settings)
    try:
        profile = service.get_or_create_profile(settings.mentor_demo_user_id)
    except Exception as exc:
        logger.warning("Mentor profile could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor memory is unavailable right now.",
        ) from exc
    return {**profile, "memory_enabled": True}


@memory_router.put("/profile")
async def update_mentor_profile(
    profile_request: dict[str, Any] = Body(default_factory=dict),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = _get_memory_service(settings)
    try:
        profile = service.upsert_profile(
            settings.mentor_demo_user_id,
            profile_request,
        )
    except Exception as exc:
        logger.warning("Mentor profile could not be saved: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor profile could not be saved right now.",
        ) from exc
    return {**profile, "memory_enabled": True}


@memory_router.get("/memory/context")
async def get_mentor_memory_context(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_memory_enabled:
        return _memory_unavailable_response(settings)

    service = _get_memory_service(settings)
    try:
        context = service.build_memory_context(settings.mentor_demo_user_id, settings)
    except Exception as exc:
        logger.warning("Mentor memory context could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor memory is unavailable right now.",
        ) from exc
    return {**context, "memory_enabled": True}


@memory_router.get("/sessions")
async def list_mentor_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    if not settings.mentor_memory_enabled:
        return []

    service = _get_memory_service(settings)
    try:
        return service.list_sessions(settings.mentor_demo_user_id, limit=limit)
    except Exception as exc:
        logger.warning("Mentor sessions could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Saved mentor sessions are unavailable right now.",
        ) from exc


@memory_router.get("/sessions/{session_id}")
async def get_mentor_session(
    session_id: int,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = _get_memory_service(settings)
    try:
        session = service.get_session(settings.mentor_demo_user_id, session_id)
    except Exception as exc:
        logger.warning("Mentor session could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Saved mentor session is unavailable right now.",
        ) from exc

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mentor session was not found.",
        )
    return session


@memory_router.delete("/sessions/{session_id}")
async def delete_mentor_session(
    session_id: int,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = _get_memory_service(settings)
    try:
        deleted = service.delete_session(settings.mentor_demo_user_id, session_id)
    except Exception as exc:
        logger.warning("Mentor session could not be deleted: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Saved mentor session could not be deleted right now.",
        ) from exc

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mentor session was not found.",
        )
    return {"deleted": True, "session_id": session_id}


@memory_router.get("/tasks")
async def list_mentor_tasks(
    task_status: str | None = Query(default=None, alias="status"),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    if not settings.mentor_memory_enabled:
        return []

    service = _get_memory_service(settings)
    try:
        return service.list_tasks(settings.mentor_demo_user_id, status=task_status)
    except Exception as exc:
        logger.warning("Mentor tasks could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor tasks are unavailable right now.",
        ) from exc


@memory_router.patch("/tasks/{task_id}")
async def update_mentor_task(
    task_id: int,
    task_request: MentorTaskStatusRequest,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = _get_memory_service(settings)
    try:
        task = service.update_task(
            settings.mentor_demo_user_id,
            task_id,
            task_request.status,
        )
    except Exception as exc:
        logger.warning("Mentor task could not be updated: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor task could not be updated right now.",
        ) from exc

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mentor task was not found.",
        )
    return task


@memory_router.post("/tasks/{task_id}/proof")
async def submit_mentor_task_proof(
    task_id: int,
    proof_request: dict[str, Any] = Body(default_factory=dict),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = _get_memory_service(settings)
    try:
        proof = service.submit_task_proof(
            settings.mentor_demo_user_id,
            task_id,
            proof_request,
        )
    except Exception as exc:
        logger.warning("Mentor task proof could not be saved: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor task proof could not be saved right now.",
        ) from exc

    if proof is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mentor task was not found.",
        )
    return {"proof": proof}


@memory_router.post("/proofs/{proof_id}/review")
async def review_mentor_task_proof(
    proof_id: int,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = _get_memory_service(settings)
    try:
        result = await service.review_task_proof(
            settings.mentor_demo_user_id,
            proof_id,
            settings,
        )
    except Exception as exc:
        logger.warning("Mentor task proof could not be reviewed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor task proof could not be reviewed right now.",
        ) from exc

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mentor task proof was not found.",
        )
    return result


@memory_router.get("/proofs")
async def list_mentor_task_proofs(
    task_id: int | None = Query(default=None),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_memory_enabled:
        return {"proofs": []}

    service = _get_memory_service(settings)
    try:
        proofs = service.list_task_proofs(
            settings.mentor_demo_user_id,
            task_id=task_id,
        )
    except Exception as exc:
        logger.warning("Mentor task proofs could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor task proofs are unavailable right now.",
        ) from exc
    return {"proofs": proofs}


@memory_router.post("/checkins")
async def create_mentor_checkin(
    checkin_request: dict[str, Any] = Body(default_factory=dict),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = _get_memory_service(settings)
    try:
        checkin = service.create_progress_checkin(
            settings.mentor_demo_user_id,
            checkin_request,
        )
    except Exception as exc:
        logger.warning("Mentor progress check-in could not be saved: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor progress check-in could not be saved right now.",
        ) from exc
    return {"checkin": checkin}


@memory_router.get("/checkins")
async def list_mentor_checkins(
    limit: int = Query(default=20, ge=1, le=100),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_memory_enabled:
        return {"checkins": []}

    service = _get_memory_service(settings)
    try:
        checkins = service.list_checkins(settings.mentor_demo_user_id, limit=limit)
    except Exception as exc:
        logger.warning("Mentor progress check-ins could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor progress check-ins are unavailable right now.",
        ) from exc
    return {"checkins": checkins}


@memory_router.get("/progress/snapshot")
async def get_mentor_progress_snapshot(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_memory_enabled:
        return {"snapshot": _memory_unavailable_response(settings)["progress_snapshot"]}

    service = _get_memory_service(settings)
    try:
        snapshot = service.build_progress_snapshot(
            settings.mentor_demo_user_id,
            settings,
        )
    except Exception as exc:
        logger.warning("Mentor progress snapshot could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor progress snapshot is unavailable right now.",
        ) from exc
    return {"snapshot": snapshot}


@memory_router.post("/knowledge/reindex")
async def reindex_mentor_knowledge(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_knowledge_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor knowledge is disabled on this server.",
        )

    service = MentorKnowledgeService(settings)
    try:
        return service.index_knowledge_files(settings)
    except Exception as exc:
        logger.warning("Mentor knowledge could not be indexed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor knowledge could not be indexed right now.",
        ) from exc


@memory_router.get("/knowledge/sources")
async def list_mentor_knowledge_sources(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_knowledge_enabled:
        return {"sources": []}

    service = MentorKnowledgeService(settings)
    try:
        sources = service.list_sources()
    except Exception as exc:
        logger.warning("Mentor knowledge sources could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor knowledge sources are unavailable right now.",
        ) from exc
    return {"sources": sources}


@memory_router.get("/knowledge/search")
async def search_mentor_knowledge(
    q: str = Query(default=""),
    limit: int = Query(default=5, ge=1, le=20),
    category: str | None = Query(default=None),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_knowledge_enabled:
        return {"results": []}

    service = MentorKnowledgeService(settings)
    try:
        return service.search(q, limit=limit, category=category)
    except Exception as exc:
        logger.warning("Mentor knowledge search failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor knowledge search is unavailable right now.",
        ) from exc


@memory_router.post("/learning-plans/generate")
async def generate_mentor_learning_plan(
    plan_request: dict[str, Any] = Body(default_factory=dict),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_learning_plan_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor learning plan generation is disabled on this server.",
        )

    service = MentorKnowledgeService(settings)
    try:
        return await service.generate_learning_plan(
            settings.mentor_demo_user_id,
            plan_request,
            settings,
        )
    except Exception as exc:
        logger.warning("Mentor learning plan could not be generated: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor learning plan could not be generated right now.",
        ) from exc


@memory_router.get("/learning-plans")
async def list_mentor_learning_plans(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_memory_enabled:
        return {"learning_plans": []}

    service = MentorKnowledgeService(settings)
    try:
        plans = service.list_learning_plans(settings.mentor_demo_user_id)
    except Exception as exc:
        logger.warning("Mentor learning plans could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor learning plans are unavailable right now.",
        ) from exc
    return {"learning_plans": plans}


@memory_router.get("/learning-plans/{plan_id}")
async def get_mentor_learning_plan(
    plan_id: int,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = MentorKnowledgeService(settings)
    try:
        plan = service.get_learning_plan(settings.mentor_demo_user_id, plan_id)
    except Exception as exc:
        logger.warning("Mentor learning plan could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor learning plan is unavailable right now.",
        ) from exc
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mentor learning plan was not found.",
        )
    return plan


@memory_router.patch("/learning-plan-items/{item_id}")
async def update_mentor_learning_plan_item(
    item_id: int,
    item_request: MentorTaskStatusRequest,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = MentorKnowledgeService(settings)
    try:
        item = service.update_learning_plan_item_status(
            settings.mentor_demo_user_id,
            item_id,
            item_request.status,
        )
    except Exception as exc:
        logger.warning("Mentor learning plan item could not be updated: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor learning plan item could not be updated right now.",
        ) from exc
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mentor learning plan item was not found.",
        )
    return item


@memory_router.post("/feedback")
async def submit_mentor_feedback(
    feedback_request: dict[str, Any] = Body(default_factory=dict),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_feedback_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor feedback is disabled on this server.",
        )

    service = MentorQualityService(settings)
    try:
        feedback = service.submit_feedback(
            settings.mentor_demo_user_id,
            feedback_request,
        )
    except Exception as exc:
        logger.warning("Mentor feedback could not be saved: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor feedback could not be saved right now.",
        ) from exc
    return {"feedback": feedback}


@memory_router.get("/feedback")
async def list_mentor_feedback(
    limit: int = Query(default=50, ge=1, le=200),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_feedback_enabled:
        return {"feedback": []}

    service = MentorQualityService(settings)
    try:
        feedback = service.list_feedback(settings.mentor_demo_user_id, limit=limit)
    except Exception as exc:
        logger.warning("Mentor feedback could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor feedback is unavailable right now.",
        ) from exc
    return {"feedback": feedback}


@memory_router.post("/evals/reindex")
async def reindex_mentor_eval_cases(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_evals_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor evals are disabled on this server.",
        )

    service = MentorQualityService(settings)
    try:
        return service.reindex_eval_cases(settings)
    except Exception as exc:
        logger.warning("Mentor eval cases could not be indexed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor eval cases could not be indexed right now.",
        ) from exc


@memory_router.get("/evals/cases")
async def list_mentor_eval_cases(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_evals_enabled:
        return {"cases": []}

    service = MentorQualityService(settings)
    try:
        cases = service.list_eval_cases(active_only=True)
    except Exception as exc:
        logger.warning("Mentor eval cases could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor eval cases are unavailable right now.",
        ) from exc
    return {"cases": cases}


@memory_router.post("/evals/run")
async def run_mentor_eval_suite(
    eval_request: dict[str, Any] = Body(default_factory=dict),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_evals_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor evals are disabled on this server.",
        )

    raw_case_keys = eval_request.get("case_keys")
    case_keys = raw_case_keys if isinstance(raw_case_keys, list) else []
    service = MentorQualityService(settings)
    try:
        return await service.run_eval_suite(
            settings,
            run_name=str(eval_request.get("run_name") or "phase-7-regression"),
            category=str(eval_request.get("category") or "") or None,
            case_keys=[str(key) for key in case_keys if str(key).strip()],
        )
    except Exception as exc:
        logger.warning("Mentor eval suite failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor eval suite could not run right now.",
        ) from exc


@memory_router.get("/evals/runs")
async def list_mentor_eval_runs(
    limit: int = Query(default=20, ge=1, le=100),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = MentorQualityService(settings)
    try:
        runs = service.list_eval_runs(limit=limit)
    except Exception as exc:
        logger.warning("Mentor eval runs could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor eval runs are unavailable right now.",
        ) from exc
    return {"runs": runs}


@memory_router.get("/evals/runs/{run_id}")
async def get_mentor_eval_run(
    run_id: int,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = MentorQualityService(settings)
    try:
        run = service.get_eval_run(run_id)
    except Exception as exc:
        logger.warning("Mentor eval run could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor eval run is unavailable right now.",
        ) from exc
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mentor eval run was not found.",
        )
    return run


@memory_router.get("/quality/dashboard")
async def get_mentor_quality_dashboard(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_quality_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor quality dashboard is disabled on this server.",
        )

    service = MentorQualityService(settings)
    try:
        return service.get_quality_dashboard(settings)
    except Exception as exc:
        logger.warning("Mentor quality dashboard could not be loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor quality dashboard is unavailable right now.",
        ) from exc


@memory_router.get("/quality/report")
async def export_mentor_quality_report(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = MentorQualityService(settings)
    try:
        return service.export_quality_report(settings)
    except Exception as exc:
        logger.warning("Mentor quality report could not be exported: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor quality report is unavailable right now.",
        ) from exc


@memory_router.post("/guardrails/check")
async def check_mentor_guardrails(
    guardrail_request: dict[str, Any] = Body(default_factory=dict),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.mentor_guardrails_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mentor guardrails are disabled on this server.",
        )

    service = MentorQualityService(settings)
    return service.deterministic_guardrail_check(
        str(guardrail_request.get("text") or ""),
        context=guardrail_request.get("context")
        if isinstance(guardrail_request.get("context"), dict)
        else {},
    )


@memory_router.get("/prompt-version")
async def get_mentor_prompt_version(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = MentorQualityService(settings)
    prompt_version = service.ensure_prompt_version()
    return {
        "active_prompt_version": prompt_version["version_key"],
        "description": prompt_version["description"],
        "available_modes": sorted(ALLOWED_MENTOR_MODES),
    }


@router.post("/session", response_model=MentorVoiceSessionResponse)
async def create_mentor_voice_session(
    profile_request: dict[str, Any] | None = Body(default=None),
    settings: Settings = Depends(get_settings),
) -> MentorVoiceSessionResponse:
    if not settings.mentor_voice_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Voice mentor is not enabled on this server.",
        )

    if not settings.openai_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OPENAI_API_KEY is required for voice mentor.",
        )

    safe_profile = sanitize_mentor_profile(profile_request)
    memory_context_text = ""
    memory_context: dict[str, Any] = {}
    memory_enabled = False
    knowledge_enabled = False
    knowledge_snippet_count = 0
    active_learning_plan_id = None
    session_id = None
    memory_service = None

    if settings.mentor_memory_enabled:
        try:
            memory_service = MentorMemoryService(settings)
            saved_profile = memory_service.get_or_create_profile(
                settings.mentor_demo_user_id,
            )
            merged_profile = _merge_session_profile(saved_profile, profile_request)
            safe_profile = sanitize_mentor_profile(merged_profile)
            memory_context = memory_service.build_memory_context(
                settings.mentor_demo_user_id,
                settings,
            )
            memory_context_text = memory_context.get("memory_context_text", "")
            active_plan = memory_context.get("active_learning_plan")
            if isinstance(active_plan, dict):
                active_learning_plan_id = active_plan.get("id")
            memory_enabled = True
        except Exception as exc:
            logger.warning("Mentor memory could not be loaded for voice session: %s", exc)

    mentor_instructions = build_mentor_instructions(safe_profile)
    mentor_instructions = _append_memory_context(
        mentor_instructions,
        memory_context_text,
    )

    if settings.mentor_knowledge_enabled:
        try:
            knowledge_service = MentorKnowledgeService(settings)
            progress_snapshot = memory_context.get("progress_snapshot", {})
            knowledge_query = knowledge_service.build_profile_based_knowledge_query(
                safe_profile,
                memory_context,
                progress_snapshot,
            )
            knowledge_context = knowledge_service.build_knowledge_context(
                knowledge_query,
                settings,
            )
            knowledge_snippet_count = len(knowledge_context.get("snippets", []))
            mentor_instructions = _append_knowledge_context(
                mentor_instructions,
                knowledge_context.get("context_text", ""),
            )
            knowledge_enabled = knowledge_snippet_count > 0
        except Exception as exc:
            logger.warning("Mentor knowledge could not be loaded for voice session: %s", exc)

    try:
        realtime_session = await create_realtime_client_secret(
            settings,
            instructions=mentor_instructions,
        )
    except MentorVoiceSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    if memory_enabled and memory_service is not None:
        try:
            saved_session = memory_service.create_session(
                settings.mentor_demo_user_id,
                safe_profile,
                started_at=datetime.utcnow().isoformat(),
            )
            session_id = saved_session["id"]
        except Exception as exc:
            logger.warning("Mentor memory session row could not be created: %s", exc)
            memory_enabled = False
            session_id = None

    return MentorVoiceSessionResponse(
        client_secret=realtime_session.client_secret,
        agent_instructions=mentor_instructions,
        model=settings.mentor_realtime_model,
        voice=settings.mentor_realtime_voice,
        expires_in=settings.mentor_realtime_token_ttl_seconds,
        realtime_url=realtime_session.realtime_url,
        mentor_mode=safe_profile["mentor_mode"],
        mentor_style=safe_profile["mentor_style"],
        preferred_language=safe_profile["preferred_language"],
        session_id=session_id,
        memory_enabled=memory_enabled,
        knowledge_enabled=knowledge_enabled,
        knowledge_snippet_count=knowledge_snippet_count,
        active_learning_plan_id=active_learning_plan_id,
        prompt_version=ACTIVE_PROMPT_VERSION,
    )


@router.post("/session-summary", response_model=MentorSessionSummaryResponse)
async def create_mentor_session_summary(
    summary_request: dict[str, Any] = Body(default_factory=dict),
    settings: Settings = Depends(get_settings),
) -> MentorSessionSummaryResponse:
    summary = await summarize_mentor_session(summary_request, settings)
    session_id = _optional_int(summary_request.get("session_id"))

    if not settings.mentor_memory_enabled:
        return MentorSessionSummaryResponse(
            **summary,
            saved=False,
            session_id=session_id,
            warning="Mentor memory is disabled on this server.",
        )

    try:
        memory_service = MentorMemoryService(settings)
        safe_payload = sanitize_summary_payload(summary_request, settings)
        saved = memory_service.complete_session(
            settings.mentor_demo_user_id,
            session_id,
            safe_payload["transcript"],
            summary,
            ended_at=safe_payload.get("ended_at"),
        )
        summary.update(
            {
                "saved": True,
                "session_id": saved["session_id"],
                "created_task_count": saved["created_task_count"],
                "created_memory_note_count": saved["created_memory_note_count"],
            }
        )
    except Exception as exc:
        logger.warning("Mentor session summary could not be persisted: %s", exc)
        summary.update(
            {
                "saved": False,
                "session_id": session_id,
                "warning": (
                    "Session summary was created, but mentor memory could "
                    "not be saved right now."
                ),
            }
        )

    return MentorSessionSummaryResponse(**summary)
