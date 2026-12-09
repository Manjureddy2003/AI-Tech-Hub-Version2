from __future__ import annotations

from datetime import datetime, timedelta
import json
import re
from typing import Any

import httpx
from sqlalchemy import delete, func, select

from backend.app.core.config import Settings
from backend.app.db.mentor_db import get_mentor_db_session
from backend.app.db.mentor_models import (
    MentorLearningPlan,
    MentorLearningPlanItem,
    MentorCheckin,
    MentorMemoryNote,
    MentorProfile,
    MentorSession,
    MentorTask,
    MentorTaskEvent,
    MentorTaskProof,
)
from backend.app.services.mentor_voice_service import (
    _build_headers,
    _extract_response_text,
    _normalize_realtime_base_url,
)


PROFILE_DEFAULTS = {
    "current_level": "fresher",
    "interest_area": "not_sure",
    "goal": "",
    "weekly_hours": 5,
    "preferred_language": "English",
    "mentor_style": "balanced",
    "default_mentor_mode": "senior_mentor",
    "learning_preferences": {},
    "strengths": [],
    "weak_areas": [],
}

ALLOWED_TASK_STATUSES = {"todo", "in_progress", "completed", "skipped"}
ALLOWED_MODES = {
    "senior_mentor",
    "professor",
    "project_guide",
    "study_planner",
    "confusion_solver",
    "strict_senior",
    "progress_reviewer",
    "learning_path_mentor",
}
ALLOWED_STYLES = {"gentle", "balanced", "strict"}
ALLOWED_PRIORITIES = {"low", "medium", "high"}
ALLOWED_PROOF_TYPES = {
    "text",
    "github_link",
    "live_demo",
    "certificate",
    "screenshot_link",
    "note",
    "other_link",
}
ALLOWED_PROOF_STATUSES = {
    "submitted",
    "accepted",
    "needs_improvement",
    "unclear",
}
ALLOWED_CHECKIN_TYPES = {"progress", "weekly_review", "blocker", "motivation"}
ALLOWED_CONFIDENCE_LEVELS = {"low", "medium", "high"}
ALLOWED_COMPLETION_RECOMMENDATIONS = {
    "complete",
    "keep_in_progress",
    "needs_more_evidence",
}
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")
_CHOICE_RE = re.compile(r"[^a-z0-9]+")


def _clean_text(value: Any, default: str = "", max_length: int = 500) -> str:
    if value is None:
        return default
    text = _CONTROL_CHARS_RE.sub(" ", str(value))
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return (text or default)[:max_length]


def _choice_key(value: Any) -> str:
    return _CHOICE_RE.sub("_", str(value or "").lower()).strip("_")


def _clean_choice(
    value: Any,
    default: str,
    allowed: set[str],
    max_length: int = 80,
) -> str:
    choice = _choice_key(_clean_text(value, default, max_length))
    return choice if choice in allowed else default


def _clean_int(value: Any, default: int, low: int, high: int) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        parsed = int(float(value))
    except (TypeError, ValueError):
        return default
    return min(high, max(low, parsed))


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _json_loads(value: str, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _clean_string_list(value: Any, max_items: int = 12, max_length: int = 160) -> list[str]:
    if isinstance(value, str):
        raw_items = [item.strip() for item in value.replace("\r", "\n").split("\n")]
    elif isinstance(value, list):
        raw_items = value
    else:
        raw_items = []

    items = []
    for item in raw_items:
        text = _clean_text(item, "", max_length)
        if text:
            items.append(text)
        if len(items) >= max_items:
            break
    return items


def _clean_int_list(value: Any, max_items: int = 50) -> list[int]:
    if not isinstance(value, list):
        return []

    ids = []
    for item in value:
        if isinstance(item, bool):
            continue
        try:
            parsed = int(item)
        except (TypeError, ValueError):
            continue
        if parsed > 0 and parsed not in ids:
            ids.append(parsed)
        if len(ids) >= max_items:
            break
    return ids


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _dt(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _sanitize_profile_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    raw = payload if isinstance(payload, dict) else {}
    return {
        "current_level": _clean_text(
            raw.get("current_level"),
            PROFILE_DEFAULTS["current_level"],
            80,
        ),
        "interest_area": _clean_text(
            raw.get("interest_area"),
            PROFILE_DEFAULTS["interest_area"],
            80,
        ),
        "goal": _clean_text(raw.get("goal"), PROFILE_DEFAULTS["goal"], 500),
        "weekly_hours": _clean_int(raw.get("weekly_hours"), 5, 1, 40),
        "preferred_language": _clean_text(
            raw.get("preferred_language"),
            PROFILE_DEFAULTS["preferred_language"],
            50,
        ),
        "mentor_style": _clean_choice(
            raw.get("mentor_style"),
            PROFILE_DEFAULTS["mentor_style"],
            ALLOWED_STYLES,
            50,
        ),
        "default_mentor_mode": _clean_choice(
            raw.get("default_mentor_mode", raw.get("mentor_mode")),
            PROFILE_DEFAULTS["default_mentor_mode"],
            ALLOWED_MODES,
            50,
        ),
        "learning_preferences": (
            raw.get("learning_preferences")
            if isinstance(raw.get("learning_preferences"), dict)
            else {}
        ),
        "strengths": _clean_string_list(raw.get("strengths")),
        "weak_areas": _clean_string_list(raw.get("weak_areas")),
    }


def _sanitize_session_profile(payload: dict[str, Any] | None) -> dict[str, Any]:
    profile = _sanitize_profile_payload(payload)
    raw = payload if isinstance(payload, dict) else {}
    profile["mentor_mode"] = _clean_choice(
        raw.get("mentor_mode", raw.get("default_mentor_mode")),
        profile["default_mentor_mode"],
        ALLOWED_MODES,
        50,
    )
    return profile


def _sanitize_proof_payload(
    payload: dict[str, Any] | None,
    settings: Settings,
) -> dict[str, Any]:
    raw = payload if isinstance(payload, dict) else {}
    return {
        "proof_type": _clean_choice(
            raw.get("proof_type"),
            "text",
            ALLOWED_PROOF_TYPES,
            40,
        ),
        "title": _clean_text(raw.get("title"), "", 160),
        "url": _clean_text(raw.get("url"), "", 800),
        "description": _clean_text(raw.get("description"), "", 1200),
        "evidence_text": _clean_text(
            raw.get("evidence_text"),
            "",
            settings.mentor_max_proof_chars,
        ),
    }


def _sanitize_checkin_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    raw = payload if isinstance(payload, dict) else {}
    return {
        "session_id": _clean_int(raw.get("session_id"), 0, 0, 10**9) or None,
        "checkin_type": _clean_choice(
            raw.get("checkin_type"),
            "progress",
            ALLOWED_CHECKIN_TYPES,
            40,
        ),
        "progress_summary": _clean_text(raw.get("progress_summary"), "", 1600),
        "blockers": _clean_string_list(raw.get("blockers"), max_items=10, max_length=220),
        "completed_task_ids": _clean_int_list(raw.get("completed_task_ids")),
        "open_task_ids": _clean_int_list(raw.get("open_task_ids")),
        "next_focus": _clean_text(raw.get("next_focus"), "", 400),
        "confidence_level": _clean_choice(
            raw.get("confidence_level"),
            "medium",
            ALLOWED_CONFIDENCE_LEVELS,
            20,
        ),
    }


def _coerce_string_list(value: Any, max_items: int = 8, max_length: int = 360) -> list[str]:
    if not isinstance(value, list):
        return []
    items = []
    for item in value[:max_items]:
        text = _clean_text(item, "", max_length)
        if text:
            items.append(text)
    return items


def _normalize_review_payload(value: Any) -> dict[str, Any]:
    data = value if isinstance(value, dict) else {}
    status = _clean_choice(
        data.get("status"),
        "unclear",
        {"accepted", "needs_improvement", "unclear"},
        40,
    )
    recommendation = _clean_choice(
        data.get("task_completion_recommendation"),
        "needs_more_evidence",
        ALLOWED_COMPLETION_RECOMMENDATIONS,
        40,
    )
    return {
        "status": status,
        "score": _clean_int(data.get("score"), 0, 0, 100),
        "summary": _clean_text(data.get("summary"), "", 800),
        "strengths": _coerce_string_list(data.get("strengths")),
        "missing_or_unclear": _coerce_string_list(data.get("missing_or_unclear")),
        "improvements": _coerce_string_list(data.get("improvements")),
        "next_step": _clean_text(data.get("next_step"), "", 400),
        "task_completion_recommendation": recommendation,
    }


class MentorMemoryService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _session(self):
        return get_mentor_db_session(self.settings)

    def create_task_event(
        self,
        user_id: str,
        task_id: int,
        event_type: str,
        old_status: str = "",
        new_status: str = "",
        note: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._session() as db:
            task = db.scalar(
                select(MentorTask).where(
                    MentorTask.user_id == user_id,
                    MentorTask.id == task_id,
                )
            )
            if task is None:
                raise ValueError("Mentor task was not found.")
            event = MentorTaskEvent(
                user_id=user_id,
                task_id=task_id,
                event_type=_clean_text(event_type, "note_added", 80),
                old_status=_clean_text(old_status, "", 40),
                new_status=_clean_text(new_status, "", 40),
                note=_clean_text(note, "", 1000),
                metadata_json=_json_dumps(metadata or {}),
            )
            db.add(event)
            db.commit()
            db.refresh(event)
            return self._task_event_to_dict(event)

    def get_or_create_profile(self, user_id: str) -> dict[str, Any]:
        with self._session() as db:
            profile = db.scalar(
                select(MentorProfile).where(MentorProfile.user_id == user_id)
            )
            if profile is None:
                profile = MentorProfile(
                    user_id=user_id,
                    current_level=PROFILE_DEFAULTS["current_level"],
                    interest_area=PROFILE_DEFAULTS["interest_area"],
                    goal=PROFILE_DEFAULTS["goal"],
                    weekly_hours=PROFILE_DEFAULTS["weekly_hours"],
                    preferred_language=PROFILE_DEFAULTS["preferred_language"],
                    mentor_style=PROFILE_DEFAULTS["mentor_style"],
                    default_mentor_mode=PROFILE_DEFAULTS["default_mentor_mode"],
                    learning_preferences_json=_json_dumps({}),
                    strengths_json=_json_dumps([]),
                    weak_areas_json=_json_dumps([]),
                )
                db.add(profile)
                db.commit()
                db.refresh(profile)
            return self._profile_to_dict(profile)

    def get_profile(self, user_id: str) -> dict[str, Any]:
        return self.get_or_create_profile(user_id)

    def upsert_profile(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        safe = _sanitize_profile_payload(payload)
        with self._session() as db:
            profile = db.scalar(
                select(MentorProfile).where(MentorProfile.user_id == user_id)
            )
            if profile is None:
                profile = MentorProfile(user_id=user_id)
                db.add(profile)

            profile.current_level = safe["current_level"]
            profile.interest_area = safe["interest_area"]
            profile.goal = safe["goal"]
            profile.weekly_hours = safe["weekly_hours"]
            profile.preferred_language = safe["preferred_language"]
            profile.mentor_style = safe["mentor_style"]
            profile.default_mentor_mode = safe["default_mentor_mode"]
            profile.learning_preferences_json = _json_dumps(
                safe["learning_preferences"]
            )
            profile.strengths_json = _json_dumps(safe["strengths"])
            profile.weak_areas_json = _json_dumps(safe["weak_areas"])
            profile.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(profile)
            return self._profile_to_dict(profile)

    def create_session(
        self,
        user_id: str,
        profile_payload: dict[str, Any],
        started_at: str | None = None,
    ) -> dict[str, Any]:
        safe = _sanitize_session_profile(profile_payload)
        with self._session() as db:
            session = MentorSession(
                user_id=user_id,
                mentor_mode=safe["mentor_mode"],
                current_level=safe["current_level"],
                interest_area=safe["interest_area"],
                goal=safe["goal"],
                weekly_hours=safe["weekly_hours"],
                preferred_language=safe["preferred_language"],
                mentor_style=safe["mentor_style"],
                started_at=_parse_datetime(started_at),
                status="active",
            )
            db.add(session)
            db.commit()
            db.refresh(session)
            return self._session_to_dict(session, task_count=0)

    def complete_session(
        self,
        user_id: str,
        session_id: int | None,
        transcript: list[dict[str, Any]],
        summary_payload: dict[str, Any],
        ended_at: str | None = None,
    ) -> dict[str, Any]:
        with self._session() as db:
            session = None
            if session_id is not None:
                session = db.scalar(
                    select(MentorSession).where(
                        MentorSession.user_id == user_id,
                        MentorSession.id == session_id,
                    )
                )
            if session is None:
                session = MentorSession(user_id=user_id, status="completed")
                db.add(session)
                db.flush()

            session.ended_at = _parse_datetime(ended_at) or datetime.utcnow()
            session.status = "completed"
            if self.settings.mentor_save_transcripts:
                session.transcript_json = _json_dumps(transcript)
            session.summary_json = _json_dumps(summary_payload)
            session.summary_text = _clean_text(summary_payload.get("summary"), "", 2000)
            session.main_confusion_or_need = _clean_text(
                summary_payload.get("main_confusion_or_need"),
                "",
                1000,
            )
            session.recommended_next_session_mode = _clean_choice(
                summary_payload.get("recommended_next_session_mode"),
                "senior_mentor",
                ALLOWED_MODES,
                50,
            )
            confidence = _clean_choice(
                summary_payload.get("confidence"),
                "medium",
                {"low", "medium", "high"},
                20,
            )
            session.confidence = confidence
            session.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(session)
            session_data = self._session_to_dict(session)

        created_tasks = self.create_tasks_from_summary(
            user_id,
            session_data["id"],
            summary_payload,
        )
        created_notes = self.create_memory_notes_from_summary(
            user_id,
            session_data["id"],
            summary_payload,
        )
        return {
            "session": session_data,
            "session_id": session_data["id"],
            "created_task_count": len(created_tasks),
            "created_memory_note_count": len(created_notes),
        }

    def list_sessions(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        limit = _clean_int(limit, 20, 1, 100)
        with self._session() as db:
            rows = db.scalars(
                select(MentorSession)
                .where(MentorSession.user_id == user_id)
                .order_by(MentorSession.created_at.desc())
                .limit(limit)
            ).all()
            return [self._session_to_dict(row, db=db) for row in rows]

    def get_session(self, user_id: str, session_id: int) -> dict[str, Any] | None:
        with self._session() as db:
            session = db.scalar(
                select(MentorSession).where(
                    MentorSession.user_id == user_id,
                    MentorSession.id == session_id,
                )
            )
            if session is None:
                return None
            return self._session_to_dict(session, include_details=True, db=db)

    def delete_session(self, user_id: str, session_id: int) -> bool:
        with self._session() as db:
            session = db.scalar(
                select(MentorSession).where(
                    MentorSession.user_id == user_id,
                    MentorSession.id == session_id,
                )
            )
            if session is None:
                return False
            db.execute(
                delete(MentorMemoryNote).where(
                    MentorMemoryNote.user_id == user_id,
                    MentorMemoryNote.session_id == session_id,
                )
            )
            tasks = db.scalars(
                select(MentorTask).where(
                    MentorTask.user_id == user_id,
                    MentorTask.session_id == session_id,
                )
            ).all()
            for task in tasks:
                task.session_id = None
            db.delete(session)
            db.commit()
            return True

    def list_tasks(
        self,
        user_id: str,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        safe_status = (
            _clean_choice(status, "", ALLOWED_TASK_STATUSES, 20) if status else ""
        )
        with self._session() as db:
            statement = select(MentorTask).where(MentorTask.user_id == user_id)
            if safe_status:
                statement = statement.where(MentorTask.status == safe_status)
            rows = db.scalars(statement.order_by(MentorTask.created_at.desc())).all()
            return [self._task_to_dict(row, db=db) for row in rows]

    def update_task(self, user_id: str, task_id: int, status: str) -> dict[str, Any] | None:
        safe_status = _clean_choice(status, "todo", ALLOWED_TASK_STATUSES, 20)
        with self._session() as db:
            task = db.scalar(
                select(MentorTask).where(
                    MentorTask.user_id == user_id,
                    MentorTask.id == task_id,
                )
            )
            if task is None:
                return None
            old_status = task.status
            task.status = safe_status
            task.completed_at = datetime.utcnow() if safe_status == "completed" else None
            task.updated_at = datetime.utcnow()
            if old_status != safe_status:
                db.add(
                    MentorTaskEvent(
                        user_id=user_id,
                        task_id=task.id,
                        event_type="status_changed",
                        old_status=old_status,
                        new_status=safe_status,
                        note=f"Task status changed from {old_status} to {safe_status}.",
                    )
                )
            db.commit()
            db.refresh(task)
            return self._task_to_dict(task, db=db)

    def create_tasks_from_summary(
        self,
        user_id: str,
        session_id: int | None,
        summary_payload: dict[str, Any],
    ) -> list[dict[str, Any]]:
        next_actions = summary_payload.get("next_actions")
        if not isinstance(next_actions, list):
            return []

        created = []
        with self._session() as db:
            for action in next_actions[:3]:
                if not isinstance(action, dict):
                    continue
                title = _clean_text(action.get("title"), "", 160)
                if not title:
                    continue
                priority = _clean_choice(
                    action.get("priority"),
                    "medium",
                    ALLOWED_PRIORITIES,
                    20,
                )
                task = MentorTask(
                    user_id=user_id,
                    session_id=session_id,
                    title=title,
                    description=_clean_text(action.get("description"), "", 700),
                    priority=priority,
                    suggested_time=_clean_text(action.get("suggested_time"), "", 80),
                    status="todo",
                    source="session_summary",
                )
                db.add(task)
                created.append(task)
            db.flush()
            for task in created:
                db.add(
                    MentorTaskEvent(
                        user_id=user_id,
                        task_id=task.id,
                        event_type="created",
                        new_status=task.status,
                        note="Task created from mentor session summary.",
                        metadata_json=_json_dumps({"session_id": session_id}),
                    )
                )
            db.commit()
            for task in created:
                db.refresh(task)
            return [self._task_to_dict(task, db=db) for task in created]

    def create_memory_notes_from_summary(
        self,
        user_id: str,
        session_id: int | None,
        summary_payload: dict[str, Any],
    ) -> list[dict[str, Any]]:
        notes = []
        summary = _clean_text(summary_payload.get("summary"), "", 1200)
        if summary:
            notes.append(("summary", summary, 2))
        confusion = _clean_text(
            summary_payload.get("main_confusion_or_need"),
            "",
            1000,
        )
        if confusion:
            notes.append(("weakness", confusion, 3))
        guidance = summary_payload.get("mentor_guidance")
        if isinstance(guidance, list):
            for item in guidance[:4]:
                content = _clean_text(item, "", 500)
                if content:
                    notes.append(("advice", content, 2))
        follow_up = _clean_text(summary_payload.get("follow_up_question"), "", 300)
        if follow_up:
            notes.append(("decision", follow_up, 1))

        created = []
        with self._session() as db:
            for note_type, content, importance in notes:
                note = MentorMemoryNote(
                    user_id=user_id,
                    session_id=session_id,
                    note_type=note_type,
                    content=content,
                    importance=importance,
                )
                db.add(note)
                created.append(note)
            db.commit()
            for note in created:
                db.refresh(note)
            return [self._memory_note_to_dict(note) for note in created]

    def submit_task_proof(
        self,
        user_id: str,
        task_id: int,
        payload: dict[str, Any],
    ) -> dict[str, Any] | None:
        safe = _sanitize_proof_payload(payload, self.settings)
        with self._session() as db:
            task = db.scalar(
                select(MentorTask).where(
                    MentorTask.user_id == user_id,
                    MentorTask.id == task_id,
                )
            )
            if task is None:
                return None

            proof = MentorTaskProof(
                user_id=user_id,
                task_id=task.id,
                session_id=task.session_id,
                proof_type=safe["proof_type"],
                title=safe["title"],
                url=safe["url"],
                description=safe["description"],
                evidence_text=safe["evidence_text"],
                review_status="submitted",
            )
            db.add(proof)
            db.flush()
            db.add(
                MentorTaskEvent(
                    user_id=user_id,
                    task_id=task.id,
                    event_type="proof_submitted",
                    old_status=task.status,
                    new_status=task.status,
                    note=safe["title"] or "Proof submitted.",
                    metadata_json=_json_dumps({"proof_id": proof.id}),
                )
            )
            db.commit()
            db.refresh(proof)
            return self._proof_to_dict(proof)

    async def review_task_proof(
        self,
        user_id: str,
        proof_id: int,
        settings: Settings,
    ) -> dict[str, Any] | None:
        with self._session() as db:
            proof = db.scalar(
                select(MentorTaskProof).where(
                    MentorTaskProof.user_id == user_id,
                    MentorTaskProof.id == proof_id,
                )
            )
            if proof is None:
                return None
            task = db.scalar(
                select(MentorTask).where(
                    MentorTask.user_id == user_id,
                    MentorTask.id == proof.task_id,
                )
            )
            if task is None:
                return None
            proof_data = self._proof_to_dict(proof)
            task_data = self._task_to_dict(task, db=db)

        if not settings.mentor_proof_review_enabled:
            review = {
                "disabled": True,
                "status": proof_data["review_status"],
                "score": proof_data["review_score"],
                "summary": "Proof review is disabled on this server.",
                "strengths": [],
                "missing_or_unclear": [],
                "improvements": [],
                "next_step": "Enable proof review to get AI feedback.",
                "task_completion_recommendation": "keep_in_progress",
            }
            return {"proof": proof_data, "review": review}

        review = await self._create_ai_proof_review(task_data, proof_data, settings)

        with self._session() as db:
            proof = db.scalar(
                select(MentorTaskProof).where(
                    MentorTaskProof.user_id == user_id,
                    MentorTaskProof.id == proof_id,
                )
            )
            if proof is None:
                return None
            task = db.scalar(
                select(MentorTask).where(
                    MentorTask.user_id == user_id,
                    MentorTask.id == proof.task_id,
                )
            )
            if task is None:
                return None

            old_status = task.status
            proof.review_json = _json_dumps(review)
            proof.review_score = review["score"]
            proof.review_status = review["status"]
            proof.updated_at = datetime.utcnow()

            if (
                review["status"] == "accepted"
                and review["task_completion_recommendation"] == "complete"
                and task.status != "completed"
            ):
                task.status = "completed"
                task.completed_at = datetime.utcnow()
                task.updated_at = datetime.utcnow()
                db.add(
                    MentorTaskEvent(
                        user_id=user_id,
                        task_id=task.id,
                        event_type="status_changed",
                        old_status=old_status,
                        new_status="completed",
                        note="Task completed after accepted proof review.",
                        metadata_json=_json_dumps({"proof_id": proof.id}),
                    )
                )

            db.add(
                MentorTaskEvent(
                    user_id=user_id,
                    task_id=task.id,
                    event_type="proof_reviewed",
                    old_status=old_status,
                    new_status=task.status,
                    note=review["summary"],
                    metadata_json=_json_dumps(
                        {
                            "proof_id": proof.id,
                            "review_status": review["status"],
                            "score": review["score"],
                            "recommendation": review[
                                "task_completion_recommendation"
                            ],
                        }
                    ),
                )
            )
            db.commit()
            db.refresh(proof)
            return {"proof": self._proof_to_dict(proof), "review": review}

    async def _create_ai_proof_review(
        self,
        task: dict[str, Any],
        proof: dict[str, Any],
        settings: Settings,
    ) -> dict[str, Any]:
        system_prompt = """You are a practical senior mentor reviewing task proof.
Return JSON only. Do not include markdown.
Rules:
- Judge only the task, user description, URL text, and evidence_text provided.
- Do not browse or fetch external URLs.
- Do not claim you inspected a GitHub repo, live demo, certificate, or screenshot unless its content was pasted in evidence_text.
- If proof is weak, vague, or only says "I did it", mark unclear or needs_improvement.
- Be honest, specific, and constructive.
- Do not overpraise.
- Give one practical next step."""

        user_prompt = f"""Review whether this proof satisfies the mentor task.

Task:
- Title: {task.get("title") or ""}
- Description: {task.get("description") or ""}
- Priority: {task.get("priority") or "medium"}
- Suggested time: {task.get("suggested_time") or ""}
- Current status: {task.get("status") or ""}

Proof:
- Type: {proof.get("proof_type") or "text"}
- Title: {proof.get("title") or ""}
- URL stored as text only, not fetched: {proof.get("url") or ""}
- Description: {proof.get("description") or ""}
- Evidence text: {proof.get("evidence_text") or ""}

Return this exact JSON shape:
{{
  "status": "accepted|needs_improvement|unclear",
  "score": 0,
  "summary": "short review",
  "strengths": ["string"],
  "missing_or_unclear": ["string"],
  "improvements": ["string"],
  "next_step": "string",
  "task_completion_recommendation": "complete|keep_in_progress|needs_more_evidence"
}}"""

        request_payload = {
            "model": settings.mentor_proof_review_model,
            "input": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
                response = await client.post(
                    f"{_normalize_realtime_base_url(settings)}/responses",
                    headers=_build_headers(settings),
                    json=request_payload,
                )
                response.raise_for_status()
                data = response.json()
            parsed = json.loads(_extract_response_text(data))
        except (httpx.HTTPError, ValueError, TypeError):
            parsed = {
                "status": "unclear",
                "score": 0,
                "summary": "Proof review could not be completed right now.",
                "strengths": [],
                "missing_or_unclear": [
                    "The review service did not return a usable result."
                ],
                "improvements": [
                    "Try again, or add clearer pasted evidence and a short explanation."
                ],
                "next_step": "Submit clearer proof or retry the review.",
                "task_completion_recommendation": "needs_more_evidence",
            }

        return _normalize_review_payload(parsed)

    def list_task_proofs(
        self,
        user_id: str,
        task_id: int | None = None,
    ) -> list[dict[str, Any]]:
        with self._session() as db:
            statement = select(MentorTaskProof).where(MentorTaskProof.user_id == user_id)
            if task_id is not None:
                statement = statement.where(MentorTaskProof.task_id == task_id)
            rows = db.scalars(statement.order_by(MentorTaskProof.created_at.desc())).all()
            return [self._proof_to_dict(row) for row in rows]

    def get_task_proof(self, user_id: str, proof_id: int) -> dict[str, Any] | None:
        with self._session() as db:
            proof = db.scalar(
                select(MentorTaskProof).where(
                    MentorTaskProof.user_id == user_id,
                    MentorTaskProof.id == proof_id,
                )
            )
            return self._proof_to_dict(proof) if proof else None

    def create_progress_checkin(
        self,
        user_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        safe = _sanitize_checkin_payload(payload)
        task_ids = set(safe["completed_task_ids"] + safe["open_task_ids"])
        if task_ids:
            with self._session() as db:
                owned_ids = set(
                    db.scalars(
                        select(MentorTask.id).where(
                            MentorTask.user_id == user_id,
                            MentorTask.id.in_(task_ids),
                        )
                    ).all()
                )
            safe["completed_task_ids"] = [
                task_id for task_id in safe["completed_task_ids"] if task_id in owned_ids
            ]
            safe["open_task_ids"] = [
                task_id for task_id in safe["open_task_ids"] if task_id in owned_ids
            ]

        with self._session() as db:
            checkin = MentorCheckin(
                user_id=user_id,
                session_id=safe["session_id"],
                checkin_type=safe["checkin_type"],
                progress_summary=safe["progress_summary"],
                blockers_json=_json_dumps(safe["blockers"]),
                completed_task_ids_json=_json_dumps(safe["completed_task_ids"]),
                open_task_ids_json=_json_dumps(safe["open_task_ids"]),
                next_focus=safe["next_focus"],
                confidence_level=safe["confidence_level"],
            )
            db.add(checkin)
            db.commit()
            db.refresh(checkin)
            return self._checkin_to_dict(checkin)

    def list_checkins(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        limit = _clean_int(limit, 20, 1, 100)
        with self._session() as db:
            rows = db.scalars(
                select(MentorCheckin)
                .where(MentorCheckin.user_id == user_id)
                .order_by(MentorCheckin.created_at.desc())
                .limit(limit)
            ).all()
            return [self._checkin_to_dict(row) for row in rows]

    def build_progress_snapshot(
        self,
        user_id: str,
        settings: Settings,
    ) -> dict[str, Any]:
        since = datetime.utcnow() - timedelta(days=settings.mentor_progress_lookback_days)
        with self._session() as db:
            open_task_count = db.scalar(
                select(func.count(MentorTask.id)).where(
                    MentorTask.user_id == user_id,
                    MentorTask.status.in_(("todo", "in_progress")),
                )
            )
            completed_task_count = db.scalar(
                select(func.count(MentorTask.id)).where(
                    MentorTask.user_id == user_id,
                    MentorTask.status == "completed",
                )
            )
            completed_rows = db.scalars(
                select(MentorTask)
                .where(
                    MentorTask.user_id == user_id,
                    MentorTask.status == "completed",
                )
                .order_by(MentorTask.updated_at.desc())
                .limit(8)
            ).all()
            proof_rows = db.scalars(
                select(MentorTaskProof)
                .where(
                    MentorTaskProof.user_id == user_id,
                    MentorTaskProof.created_at >= since,
                )
                .order_by(MentorTaskProof.created_at.desc())
                .limit(8)
            ).all()
            open_rows = db.scalars(
                select(MentorTask)
                .where(
                    MentorTask.user_id == user_id,
                    MentorTask.status.in_(("todo", "in_progress")),
                )
                .order_by(MentorTask.created_at.desc())
                .limit(5)
            ).all()

        recent_checkins = self.list_checkins(user_id, limit=5)
        blockers = []
        for checkin in recent_checkins:
            for blocker in checkin.get("blockers", []):
                if blocker not in blockers:
                    blockers.append(blocker)
                if len(blockers) >= 8:
                    break

        next_focus = ""
        for checkin in recent_checkins:
            if checkin.get("next_focus"):
                next_focus = checkin["next_focus"]
                break
        if not next_focus and open_rows:
            next_focus = open_rows[0].title

        return {
            "open_task_count": int(open_task_count or 0),
            "completed_task_count": int(completed_task_count or 0),
            "recent_completed_tasks": [self._task_to_dict(row) for row in completed_rows],
            "recent_proofs": [self._proof_to_dict(row) for row in proof_rows],
            "recent_checkins": recent_checkins,
            "blockers": blockers,
            "next_focus": next_focus,
        }

    def build_memory_context(self, user_id: str, settings: Settings) -> dict[str, Any]:
        profile = self.get_or_create_profile(user_id)
        recent_sessions = self.list_sessions(
            user_id,
            limit=settings.mentor_max_memory_sessions,
        )
        with self._session() as db:
            task_rows = db.scalars(
                select(MentorTask)
                .where(
                    MentorTask.user_id == user_id,
                    MentorTask.status.in_(("todo", "in_progress")),
                )
                .order_by(MentorTask.created_at.desc())
                .limit(settings.mentor_max_open_tasks_in_context)
            ).all()
            open_tasks = [self._task_to_dict(row) for row in task_rows]

        with self._session() as db:
            note_rows = db.scalars(
                select(MentorMemoryNote)
                .where(MentorMemoryNote.user_id == user_id)
                .order_by(
                    MentorMemoryNote.importance.desc(),
                    MentorMemoryNote.created_at.desc(),
                )
                .limit(12)
            ).all()
            memory_notes = [self._memory_note_to_dict(row) for row in note_rows]

        progress_snapshot = self.build_progress_snapshot(user_id, settings)
        active_learning_plan = self._get_active_learning_plan_summary(user_id)
        text = self._build_memory_context_text(
            profile,
            recent_sessions,
            open_tasks,
            memory_notes,
            progress_snapshot,
            active_learning_plan,
        )
        max_chars = settings.mentor_max_memory_context_chars
        return {
            "profile": profile,
            "recent_sessions": recent_sessions,
            "open_tasks": open_tasks,
            "memory_notes": memory_notes,
            "progress_snapshot": progress_snapshot,
            "active_learning_plan": active_learning_plan,
            "memory_context_text": text[:max_chars],
        }

    def _get_active_learning_plan_summary(self, user_id: str) -> dict[str, Any] | None:
        with self._session() as db:
            plan = db.scalar(
                select(MentorLearningPlan)
                .where(
                    MentorLearningPlan.user_id == user_id,
                    MentorLearningPlan.status == "active",
                )
                .order_by(MentorLearningPlan.created_at.desc())
                .limit(1)
            )
            if plan is None:
                return None

            open_items = db.scalars(
                select(MentorLearningPlanItem)
                .where(
                    MentorLearningPlanItem.user_id == user_id,
                    MentorLearningPlanItem.learning_plan_id == plan.id,
                    MentorLearningPlanItem.status.in_(("todo", "in_progress")),
                )
                .order_by(
                    MentorLearningPlanItem.week_number.asc(),
                    MentorLearningPlanItem.id.asc(),
                )
                .limit(6)
            ).all()
            current_week = open_items[0].week_number if open_items else 1
            return {
                "id": plan.id,
                "title": plan.title,
                "goal": plan.goal,
                "weeks": plan.weeks,
                "status": plan.status,
                "current_week": current_week,
                "open_items": [
                    {
                        "id": item.id,
                        "week_number": item.week_number,
                        "title": item.title,
                        "description": item.description,
                        "task_type": item.task_type,
                        "estimated_hours": item.estimated_hours,
                        "proof_required": item.proof_required,
                        "status": item.status,
                    }
                    for item in open_items
                ],
            }

    def _build_memory_context_text(
        self,
        profile: dict[str, Any],
        recent_sessions: list[dict[str, Any]],
        open_tasks: list[dict[str, Any]],
        memory_notes: list[dict[str, Any]],
        progress_snapshot: dict[str, Any] | None = None,
        active_learning_plan: dict[str, Any] | None = None,
    ) -> str:
        lines = [
            "Profile:",
            f"- Current level: {profile['current_level']}",
            f"- Interest area: {profile['interest_area']}",
            f"- Goal: {profile['goal']}",
            f"- Weekly hours: {profile['weekly_hours']}",
            f"- Preferred language: {profile['preferred_language']}",
            f"- Mentor style: {profile['mentor_style']}",
        ]

        if recent_sessions:
            lines.append("Recent sessions:")
            for session in recent_sessions:
                if not session.get("summary_text"):
                    continue
                lines.append(
                    f"- {session.get('created_at')}: {session['summary_text']}"
                )
                if session.get("main_confusion_or_need"):
                    lines.append(
                        f"  Main confusion: {session['main_confusion_or_need']}"
                    )

        if open_tasks:
            lines.append("Open tasks:")
            for task in open_tasks:
                lines.append(
                    f"- {task['title']} ({task['priority']}, {task.get('suggested_time') or 'time not set'}): {task.get('description') or ''}"
                )

        progress = progress_snapshot or {}
        if progress:
            lines.append("Progress snapshot:")
            lines.append(
                f"- Open tasks: {progress.get('open_task_count', 0)}; completed tasks: {progress.get('completed_task_count', 0)}"
            )
            completed = progress.get("recent_completed_tasks") or []
            if completed:
                lines.append("Recently completed tasks:")
                for task in completed[:3]:
                    lines.append(f"- {task.get('title')} ({task.get('completed_at') or task.get('updated_at')})")
            proofs = progress.get("recent_proofs") or []
            if proofs:
                lines.append("Recent proof feedback:")
                for proof in proofs[:4]:
                    review = proof.get("review") or {}
                    summary = review.get("summary") or proof.get("description") or proof.get("title")
                    lines.append(
                        f"- {proof.get('title') or 'Proof'}: {proof.get('review_status')} ({proof.get('review_score')}/100). {summary}"
                    )
            checkins = progress.get("recent_checkins") or []
            if checkins:
                latest = checkins[0]
                lines.append("Latest progress check-in:")
                lines.append(
                    f"- {latest.get('progress_summary') or 'No summary'}; next focus: {latest.get('next_focus') or 'not set'}"
                )
            blockers = progress.get("blockers") or []
            if blockers:
                lines.append("Recent blockers:")
                for blocker in blockers[:4]:
                    lines.append(f"- {blocker}")

        if memory_notes:
            lines.append("Memory notes:")
            for note in memory_notes:
                lines.append(f"- {note['note_type']}: {note['content']}")

        if active_learning_plan:
            lines.append("Active learning plan:")
            lines.append(
                f"- Title: {active_learning_plan.get('title')}; current week: {active_learning_plan.get('current_week')}"
            )
            open_items = active_learning_plan.get("open_items") or []
            if open_items:
                lines.append("Open learning plan items:")
                for item in open_items[:4]:
                    lines.append(
                        f"- Week {item.get('week_number')}: {item.get('title')} ({item.get('status')})"
                    )

        if len(lines) <= 7:
            lines.append("No previous mentor memory is available yet.")

        return "\n".join(lines)

    def _profile_to_dict(self, profile: MentorProfile) -> dict[str, Any]:
        return {
            "id": profile.id,
            "user_id": profile.user_id,
            "current_level": profile.current_level,
            "interest_area": profile.interest_area,
            "goal": profile.goal,
            "weekly_hours": profile.weekly_hours,
            "preferred_language": profile.preferred_language,
            "mentor_style": profile.mentor_style,
            "default_mentor_mode": profile.default_mentor_mode,
            "learning_preferences": _json_loads(
                profile.learning_preferences_json,
                {},
            ),
            "strengths": _json_loads(profile.strengths_json, []),
            "weak_areas": _json_loads(profile.weak_areas_json, []),
            "created_at": _dt(profile.created_at),
            "updated_at": _dt(profile.updated_at),
        }

    def _session_to_dict(
        self,
        session: MentorSession,
        include_details: bool = False,
        db=None,
        task_count: int | None = None,
    ) -> dict[str, Any]:
        if task_count is None and db is not None:
            task_count = db.scalar(
                select(func.count(MentorTask.id)).where(
                    MentorTask.user_id == session.user_id,
                    MentorTask.session_id == session.id,
                )
            )
        data = {
            "id": session.id,
            "user_id": session.user_id,
            "mentor_mode": session.mentor_mode,
            "current_level": session.current_level,
            "interest_area": session.interest_area,
            "goal": session.goal,
            "weekly_hours": session.weekly_hours,
            "preferred_language": session.preferred_language,
            "mentor_style": session.mentor_style,
            "started_at": _dt(session.started_at),
            "ended_at": _dt(session.ended_at),
            "status": session.status,
            "summary_text": session.summary_text,
            "main_confusion_or_need": session.main_confusion_or_need,
            "recommended_next_session_mode": session.recommended_next_session_mode,
            "confidence": session.confidence,
            "created_at": _dt(session.created_at),
            "updated_at": _dt(session.updated_at),
            "task_count": int(task_count or 0),
        }
        if include_details:
            data["transcript"] = _json_loads(session.transcript_json, [])
            data["summary"] = _json_loads(session.summary_json, {})
            if db is not None:
                task_ids = db.scalars(
                    select(MentorTask.id).where(
                        MentorTask.user_id == session.user_id,
                        MentorTask.session_id == session.id,
                    )
                ).all()
                proof_statement = select(MentorTaskProof).where(
                    MentorTaskProof.user_id == session.user_id,
                    MentorTaskProof.session_id == session.id,
                )
                if task_ids:
                    proof_statement = select(MentorTaskProof).where(
                        MentorTaskProof.user_id == session.user_id,
                        (
                            (MentorTaskProof.session_id == session.id)
                            | (MentorTaskProof.task_id.in_(task_ids))
                        ),
                    )
                proof_rows = db.scalars(
                    proof_statement.order_by(MentorTaskProof.created_at.desc())
                ).all()
                event_rows = []
                if task_ids:
                    event_rows = db.scalars(
                        select(MentorTaskEvent)
                        .where(
                            MentorTaskEvent.user_id == session.user_id,
                            MentorTaskEvent.task_id.in_(task_ids),
                        )
                        .order_by(MentorTaskEvent.created_at.desc())
                    ).all()
                data["task_proofs"] = [self._proof_to_dict(row) for row in proof_rows]
                data["task_events"] = [
                    self._task_event_to_dict(row) for row in event_rows
                ]
        return data

    def _task_to_dict(self, task: MentorTask, db=None) -> dict[str, Any]:
        data = {
            "id": task.id,
            "user_id": task.user_id,
            "session_id": task.session_id,
            "title": task.title,
            "description": task.description,
            "priority": task.priority,
            "suggested_time": task.suggested_time,
            "status": task.status,
            "source": task.source,
            "created_at": _dt(task.created_at),
            "updated_at": _dt(task.updated_at),
            "completed_at": _dt(task.completed_at),
        }
        if db is not None:
            latest_proof = db.scalar(
                select(MentorTaskProof)
                .where(
                    MentorTaskProof.user_id == task.user_id,
                    MentorTaskProof.task_id == task.id,
                )
                .order_by(MentorTaskProof.created_at.desc())
                .limit(1)
            )
            proof_count = db.scalar(
                select(func.count(MentorTaskProof.id)).where(
                    MentorTaskProof.user_id == task.user_id,
                    MentorTaskProof.task_id == task.id,
                )
            )
            event_count = db.scalar(
                select(func.count(MentorTaskEvent.id)).where(
                    MentorTaskEvent.user_id == task.user_id,
                    MentorTaskEvent.task_id == task.id,
                )
            )
            data["latest_proof"] = (
                self._proof_to_dict(latest_proof) if latest_proof else None
            )
            data["proof_count"] = int(proof_count or 0)
            data["event_count"] = int(event_count or 0)
        return data

    def _memory_note_to_dict(self, note: MentorMemoryNote) -> dict[str, Any]:
        return {
            "id": note.id,
            "user_id": note.user_id,
            "session_id": note.session_id,
            "note_type": note.note_type,
            "content": note.content,
            "importance": note.importance,
            "created_at": _dt(note.created_at),
        }

    def _proof_to_dict(self, proof: MentorTaskProof) -> dict[str, Any]:
        review = _json_loads(proof.review_json, {})
        return {
            "id": proof.id,
            "user_id": proof.user_id,
            "task_id": proof.task_id,
            "session_id": proof.session_id,
            "proof_type": proof.proof_type,
            "title": proof.title,
            "url": proof.url,
            "description": proof.description,
            "evidence_text": proof.evidence_text,
            "review": review,
            "review_score": proof.review_score,
            "review_status": proof.review_status,
            "created_at": _dt(proof.created_at),
            "updated_at": _dt(proof.updated_at),
        }

    def _checkin_to_dict(self, checkin: MentorCheckin) -> dict[str, Any]:
        return {
            "id": checkin.id,
            "user_id": checkin.user_id,
            "session_id": checkin.session_id,
            "checkin_type": checkin.checkin_type,
            "progress_summary": checkin.progress_summary,
            "blockers": _json_loads(checkin.blockers_json, []),
            "completed_task_ids": _json_loads(
                checkin.completed_task_ids_json,
                [],
            ),
            "open_task_ids": _json_loads(checkin.open_task_ids_json, []),
            "next_focus": checkin.next_focus,
            "confidence_level": checkin.confidence_level,
            "created_at": _dt(checkin.created_at),
        }

    def _task_event_to_dict(self, event: MentorTaskEvent) -> dict[str, Any]:
        return {
            "id": event.id,
            "user_id": event.user_id,
            "task_id": event.task_id,
            "event_type": event.event_type,
            "old_status": event.old_status,
            "new_status": event.new_status,
            "note": event.note,
            "metadata": _json_loads(event.metadata_json, {}),
            "created_at": _dt(event.created_at),
        }

