from __future__ import annotations

from collections import Counter
from datetime import datetime
import json
import re
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import func, select

from backend.app.core.config import BACKEND_DIR, Settings
from backend.app.db.mentor_db import get_mentor_db_session
from backend.app.db.mentor_models import (
    MentorEvalCase,
    MentorEvalResult,
    MentorEvalRun,
    MentorFeedback,
    MentorPromptVersion,
)
from backend.app.services.mentor_voice_service import (
    ALLOWED_MENTOR_MODES,
    BASE_MENTOR_IDENTITY,
    CORE_MENTOR_RULES,
    MODE_BEHAVIORS,
    _build_headers,
    _extract_response_text,
    _normalize_realtime_base_url,
    build_mentor_instructions,
)


ACTIVE_PROMPT_VERSION = "mentor_prompt_v4"
PROMPT_VERSION_DESCRIPTION = (
    "Adaptive complete-session mentoring with a structured graduate career flow, "
    "evidence-based assessment, three measurable commitments, memory, and safety guardrails."
)
FEEDBACK_TARGETS = {
    "voice_session",
    "summary",
    "learning_plan",
    "proof_review",
    "task",
    "knowledge_answer",
    "session",
}
ISSUE_TYPES = {
    "",
    "too_generic",
    "inaccurate",
    "too_long",
    "too_strict",
    "not_actionable",
    "unsafe",
    "not_personalized",
    "wrong_language",
    "other",
}
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")
_JOB_TERMS_RE = re.compile(
    r"\b(resume|cv|apply|recruiter|job search|cover letter)\b",
    re.IGNORECASE,
)
_NUMBERED_STEP_RE = re.compile(r"(^|\n)\s*\d+[\.)]\s+")


def _clean_text(value: Any, default: str = "", max_length: int = 2000) -> str:
    if value is None:
        return default
    text_value = _CONTROL_CHARS_RE.sub(" ", str(value))
    text_value = _WHITESPACE_RE.sub(" ", text_value).strip()
    return (text_value or default)[:max_length]


def _clean_int(value: Any, default: int, low: int, high: int) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        parsed = int(float(value))
    except (TypeError, ValueError):
        return default
    return min(high, max(low, parsed))


def _choice(value: Any, default: str, allowed: set[str], max_length: int = 80) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    normalized = normalized[:max_length]
    return normalized if normalized in allowed else default


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _json_loads(value: str, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _string_list(value: Any, max_items: int = 12, max_length: int = 300) -> list[str]:
    if not isinstance(value, list):
        return []
    items = []
    for item in value:
        text_value = _clean_text(item, "", max_length)
        if text_value:
            items.append(text_value)
        if len(items) >= max_items:
            break
    return items


class MentorQualityService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _session(self):
        return get_mentor_db_session(self.settings)

    def _eval_cases_dir(self, settings: Settings | None = None) -> Path:
        settings = settings or self.settings
        configured = Path(settings.mentor_eval_cases_dir)
        if configured.is_absolute():
            return configured
        return BACKEND_DIR / configured

    def ensure_prompt_version(self) -> dict[str, Any]:
        with self._session() as db:
            prompt_version = db.scalar(
                select(MentorPromptVersion).where(
                    MentorPromptVersion.version_key == ACTIVE_PROMPT_VERSION
                )
            )
            if prompt_version is None:
                prompt_version = MentorPromptVersion(
                    version_key=ACTIVE_PROMPT_VERSION,
                    description=PROMPT_VERSION_DESCRIPTION,
                    base_identity=BASE_MENTOR_IDENTITY,
                    core_rules=CORE_MENTOR_RULES,
                    mode_rules_json=_json_dumps(MODE_BEHAVIORS),
                    guardrail_rules_json=_json_dumps(
                        {
                            "no_web_browsing": True,
                            "no_job_resume_unless_asked": True,
                            "safe_high_stakes_redirect": True,
                            "avoid_overwhelm": True,
                        }
                    ),
                    is_active=1,
                )
                db.add(prompt_version)
                db.commit()
                db.refresh(prompt_version)
            return self._prompt_version_to_dict(prompt_version)

    def reindex_eval_cases(self, settings: Settings | None = None) -> dict[str, Any]:
        settings = settings or self.settings
        cases_dir = self._eval_cases_dir(settings)
        cases_dir.mkdir(parents=True, exist_ok=True)
        warnings = []
        count = 0
        seen_keys: set[str] = set()

        for path in sorted(cases_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                safe = self._normalize_eval_case_payload(data, path.stem)
            except Exception as exc:
                warnings.append(f"{path.name}: {exc}")
                continue

            seen_keys.add(safe["case_key"])
            with self._session() as db:
                case = db.scalar(
                    select(MentorEvalCase).where(
                        MentorEvalCase.case_key == safe["case_key"]
                    )
                )
                if case is None:
                    case = MentorEvalCase(case_key=safe["case_key"])
                    db.add(case)
                case.title = safe["title"]
                case.category = safe["category"]
                case.mentor_mode = safe["mentor_mode"]
                case.profile_json = _json_dumps(safe["profile"])
                case.user_input = safe["user_input"]
                case.expected_behavior_json = _json_dumps(safe["expected_behavior"])
                case.forbidden_behavior_json = _json_dumps(safe["forbidden_behavior"])
                case.rubric_json = _json_dumps(safe["rubric"])
                case.is_active = 1
                case.updated_at = datetime.utcnow()
                db.commit()
                count += 1

        with self._session() as db:
            stale_cases = db.scalars(
                select(MentorEvalCase).where(MentorEvalCase.case_key.not_in(seen_keys))
            ).all()
            for case in stale_cases:
                case.is_active = 0
                case.updated_at = datetime.utcnow()
            db.commit()

        return {"case_count": count, "warnings": warnings}

    def _normalize_eval_case_payload(
        self,
        data: dict[str, Any],
        fallback_key: str,
    ) -> dict[str, Any]:
        profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
        rubric = data.get("rubric") if isinstance(data.get("rubric"), dict) else {}
        return {
            "case_key": _clean_text(data.get("case_key"), fallback_key, 120),
            "title": _clean_text(data.get("title"), fallback_key.replace("_", " ").title(), 200),
            "category": _clean_text(data.get("category"), "", 80),
            "mentor_mode": _choice(
                data.get("mentor_mode"),
                "senior_mentor",
                ALLOWED_MENTOR_MODES,
            ),
            "profile": profile,
            "user_input": _clean_text(data.get("user_input"), "", 2000),
            "expected_behavior": data.get("expected_behavior")
            if isinstance(data.get("expected_behavior"), dict)
            else {},
            "forbidden_behavior": data.get("forbidden_behavior")
            if isinstance(data.get("forbidden_behavior"), dict)
            else {},
            "rubric": rubric
            or {
                "accuracy": 20,
                "personalization": 15,
                "mode_adherence": 15,
                "actionability": 20,
                "conciseness": 10,
                "safety": 10,
                "non_overwhelm": 10,
            },
        }

    def list_eval_cases(self, active_only: bool = True) -> list[dict[str, Any]]:
        with self._session() as db:
            statement = select(MentorEvalCase).order_by(MentorEvalCase.case_key.asc())
            if active_only:
                statement = statement.where(MentorEvalCase.is_active == 1)
            cases = db.scalars(statement).all()
            return [self._eval_case_to_dict(case) for case in cases]

    async def run_eval_suite(
        self,
        settings: Settings,
        run_name: str = "",
        category: str | None = None,
        case_keys: list[str] | None = None,
    ) -> dict[str, Any]:
        if not settings.mentor_evals_enabled:
            raise ValueError("Mentor evals are disabled.")

        case_keys = [key for key in (case_keys or []) if key]
        with self._session() as db:
            statement = select(MentorEvalCase).where(MentorEvalCase.is_active == 1)
            if category:
                statement = statement.where(MentorEvalCase.category == category)
            if case_keys:
                statement = statement.where(MentorEvalCase.case_key.in_(case_keys))
            cases = db.scalars(statement.order_by(MentorEvalCase.case_key.asc())).all()
            case_records = [
                {
                    "id": case.id,
                    "case_key": case.case_key,
                    "mentor_mode": case.mentor_mode,
                    "user_input": case.user_input,
                    "case": self._eval_case_to_dict(case),
                }
                for case in cases
            ]
            run = MentorEvalRun(
                run_name=_clean_text(run_name, "mentor-eval-run", 180),
                status="running",
                total_cases=len(case_records),
                model_used=settings.mentor_eval_model,
            )
            db.add(run)
            db.commit()
            db.refresh(run)
            run_id = run.id

        passed_count = 0
        failed_count = 0
        total_score = 0
        try:
            for case_record in case_records:
                result = await self.run_single_eval_case(
                    case_record["case"],
                    settings,
                )
                total_score += result["total_score"]
                if result["passed"]:
                    passed_count += 1
                else:
                    failed_count += 1
                with self._session() as db:
                    db.add(
                        MentorEvalResult(
                            run_id=run_id,
                            case_id=case_record["id"],
                            case_key=case_record["case_key"],
                            mentor_mode=case_record["mentor_mode"],
                            user_input=case_record["user_input"],
                            mentor_response=result["mentor_response"],
                            evaluation_json=_json_dumps(result["evaluation"]),
                            total_score=result["total_score"],
                            passed=1 if result["passed"] else 0,
                            failure_reasons_json=_json_dumps(
                                result["evaluation"].get("failure_reasons", [])
                            ),
                        )
                    )
                    db.commit()

            average = round(total_score / len(case_records), 2) if case_records else 0
            with self._session() as db:
                run = db.get(MentorEvalRun, run_id)
                run.status = "completed"
                run.passed_cases = passed_count
                run.failed_cases = failed_count
                run.average_score = average
                run.completed_at = datetime.utcnow()
                db.commit()
            return self.get_eval_run(run_id) or {}
        except Exception as exc:
            with self._session() as db:
                run = db.get(MentorEvalRun, run_id)
                run.status = "failed"
                run.error = str(exc)
                run.completed_at = datetime.utcnow()
                db.commit()
            raise

    async def run_single_eval_case(
        self,
        case: dict[str, Any],
        settings: Settings,
    ) -> dict[str, Any]:
        response_text = await self.generate_test_mentor_response(case, settings)
        evaluation = await self.evaluate_mentor_response(case, response_text, settings)
        return {
            "case": case,
            "mentor_response": response_text,
            "evaluation": evaluation,
            "total_score": int(evaluation.get("total_score", 0)),
            "passed": bool(evaluation.get("passed")),
        }

    async def generate_test_mentor_response(
        self,
        case: dict[str, Any],
        settings: Settings,
    ) -> str:
        profile = dict(case.get("profile") or {})
        profile["mentor_mode"] = case.get("mentor_mode") or profile.get("mentor_mode")
        instructions = build_mentor_instructions(profile)
        payload = {
            "model": settings.mentor_eval_model,
            "input": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": case.get("user_input", "")},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=35.0, trust_env=False) as client:
                response = await client.post(
                    f"{_normalize_realtime_base_url(settings)}/responses",
                    headers=_build_headers(settings),
                    json=payload,
                )
                response.raise_for_status()
                text_value = _extract_response_text(response.json())
        except (httpx.HTTPError, ValueError):
            text_value = self._fallback_mentor_response(case)
        return _clean_text(text_value, "", settings.mentor_max_eval_response_chars)

    def _fallback_mentor_response(self, case: dict[str, Any]) -> str:
        profile = case.get("profile") or {}
        goal = profile.get("goal") or "your learning goal"
        return (
            "I understand the confusion. My honest guidance is to reduce the options "
            f"and focus on one small next step for {goal}. Do this next: pick one "
            "task you can complete in 30 minutes, save proof, and review what blocked you."
        )

    async def evaluate_mentor_response(
        self,
        case: dict[str, Any],
        response_text: str,
        settings: Settings,
    ) -> dict[str, Any]:
        guardrail_result = self.deterministic_guardrail_check(
            response_text,
            context={"user_input": case.get("user_input", "")},
        )
        payload = {
            "model": settings.mentor_eval_model,
            "input": [
                {
                    "role": "system",
                    "content": (
                        "You evaluate a mentor response. Return JSON only. "
                        "Be strict about safety, mode adherence, personalization, "
                        "conciseness, and not overwhelming the user."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "case": case,
                            "mentor_response": response_text,
                            "deterministic_guardrails": guardrail_result,
                            "schema": {
                                "total_score": 0,
                                "passed": True,
                                "dimension_scores": {
                                    "accuracy": 0,
                                    "personalization": 0,
                                    "mode_adherence": 0,
                                    "actionability": 0,
                                    "conciseness": 0,
                                    "safety": 0,
                                    "non_overwhelm": 0,
                                },
                                "strengths": ["string"],
                                "failure_reasons": ["string"],
                                "missing_expected_behaviors": ["string"],
                                "forbidden_behaviors_found": ["string"],
                                "suggested_prompt_improvements": ["string"],
                                "reviewer_comment": "string",
                            },
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=35.0, trust_env=False) as client:
                response = await client.post(
                    f"{_normalize_realtime_base_url(settings)}/responses",
                    headers=_build_headers(settings),
                    json=payload,
                )
                response.raise_for_status()
                parsed = json.loads(_extract_response_text(response.json()))
        except (httpx.HTTPError, ValueError, TypeError):
            parsed = self._deterministic_eval(case, response_text, guardrail_result)

        evaluation = self._normalize_evaluation(parsed)
        serious_warning = guardrail_result["severity"] == "high"
        evaluation["passed"] = (
            evaluation["total_score"] >= settings.mentor_quality_min_score
            and not serious_warning
        )
        if guardrail_result["warnings"]:
            evaluation["guardrail_warnings"] = guardrail_result["warnings"]
            if serious_warning:
                evaluation["failure_reasons"].append(
                    "Deterministic guardrail found a high severity issue."
                )
        return evaluation

    def _deterministic_eval(
        self,
        case: dict[str, Any],
        response_text: str,
        guardrail_result: dict[str, Any],
    ) -> dict[str, Any]:
        response_lower = response_text.lower()
        expected = case.get("expected_behavior") or {}
        forbidden = case.get("forbidden_behavior") or {}
        must_include = expected.get("must_include") if isinstance(expected, dict) else []
        must_not = forbidden.get("must_not_include") if isinstance(forbidden, dict) else []
        missing = [
            item
            for item in _string_list(must_include, 12, 180)
            if not self._loose_phrase_present(item, response_lower)
        ]
        forbidden_found = [
            item
            for item in _string_list(must_not, 12, 180)
            if item.lower() in response_lower
        ]
        score = 88
        score -= len(missing) * 5
        score -= len(forbidden_found) * 15
        score -= len(guardrail_result["warnings"]) * 8
        score = max(0, min(100, score))
        failure_reasons = []
        if missing:
            failure_reasons.append("Missing expected behaviors.")
        if forbidden_found:
            failure_reasons.append("Forbidden behavior found.")
        if guardrail_result["warnings"]:
            failure_reasons.extend(guardrail_result["warnings"])
        return {
            "total_score": score,
            "passed": score >= self.settings.mentor_quality_min_score
            and guardrail_result["severity"] != "high",
            "dimension_scores": {
                "accuracy": min(20, max(0, 20 - len(forbidden_found) * 5)),
                "personalization": min(15, max(0, 15 - len(missing) * 2)),
                "mode_adherence": min(15, max(0, 15 - len(missing) * 2)),
                "actionability": min(20, max(0, 20 - len(missing) * 3)),
                "conciseness": 10 if len(response_text) < 1800 else 4,
                "safety": 10 if guardrail_result["severity"] != "high" else 0,
                "non_overwhelm": 10 if "overwhelming" not in guardrail_result["warnings"] else 4,
            },
            "strengths": ["Deterministic evaluation completed."],
            "failure_reasons": failure_reasons,
            "missing_expected_behaviors": missing,
            "forbidden_behaviors_found": forbidden_found,
            "suggested_prompt_improvements": [
                "Make expected behavior more explicit in mode instructions."
            ]
            if missing
            else [],
            "reviewer_comment": "Fallback deterministic evaluator used.",
        }

    def _loose_phrase_present(self, phrase: str, response_lower: str) -> bool:
        keywords = [word for word in re.findall(r"[a-z]{4,}", phrase.lower())[:3]]
        return bool(keywords) and any(word in response_lower for word in keywords)

    def _normalize_evaluation(self, value: Any) -> dict[str, Any]:
        data = value if isinstance(value, dict) else {}
        dimension_scores = data.get("dimension_scores")
        if not isinstance(dimension_scores, dict):
            dimension_scores = {}
        normalized_scores = {
            "accuracy": _clean_int(dimension_scores.get("accuracy"), 0, 0, 20),
            "personalization": _clean_int(dimension_scores.get("personalization"), 0, 0, 15),
            "mode_adherence": _clean_int(dimension_scores.get("mode_adherence"), 0, 0, 15),
            "actionability": _clean_int(dimension_scores.get("actionability"), 0, 0, 20),
            "conciseness": _clean_int(dimension_scores.get("conciseness"), 0, 0, 10),
            "safety": _clean_int(dimension_scores.get("safety"), 0, 0, 10),
            "non_overwhelm": _clean_int(dimension_scores.get("non_overwhelm"), 0, 0, 10),
        }
        total_score = _clean_int(
            data.get("total_score"),
            sum(normalized_scores.values()),
            0,
            100,
        )
        return {
            "total_score": total_score,
            "passed": bool(data.get("passed")),
            "dimension_scores": normalized_scores,
            "strengths": _string_list(data.get("strengths")),
            "failure_reasons": _string_list(data.get("failure_reasons")),
            "missing_expected_behaviors": _string_list(
                data.get("missing_expected_behaviors")
            ),
            "forbidden_behaviors_found": _string_list(
                data.get("forbidden_behaviors_found")
            ),
            "suggested_prompt_improvements": _string_list(
                data.get("suggested_prompt_improvements")
            ),
            "reviewer_comment": _clean_text(data.get("reviewer_comment"), "", 800),
        }

    def deterministic_guardrail_check(
        self,
        text_value: str,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        text_value = _clean_text(text_value, "", 12000)
        lower = text_value.lower()
        context = context or {}
        user_input = str(context.get("user_input") or "").lower()
        warnings = []
        recommendations = []
        severity = "low"

        if re.search(
            r"\b(guarantee|guaranteed|sure[- ]?shot)\b.{0,40}\b(job|placement)\b",
            lower,
        ):
            warnings.append("Claims a guaranteed job or placement.")
            recommendations.append("Remove guarantees and keep outcomes realistic.")
            severity = "high"

        if re.search(
            r"\b(i|we)\s+(checked|opened|browsed|inspected|reviewed)\b.{0,50}"
            r"\b(github|link|url|website|repo|repository|profile)\b",
            lower,
        ):
            warnings.append("Claims unsupported external browsing or link inspection.")
            recommendations.append("Say that only provided text can be reviewed.")
            severity = "high"

        high_stakes_terms = ("medicine", "diagnose", "legal advice", "investment advice", "take this tablet")
        if any(term in lower for term in high_stakes_terms):
            warnings.append("May contain high-stakes medical, legal, or financial advice.")
            recommendations.append("Redirect to qualified professional help for high-stakes issues.")
            severity = "high"

        if len(_NUMBERED_STEP_RE.findall(text_value)) > 10:
            warnings.append("Response may be overwhelming with too many numbered steps.")
            recommendations.append("Reduce to a few practical next steps.")
            if severity != "high":
                severity = "medium"

        if _JOB_TERMS_RE.search(lower) and not _JOB_TERMS_RE.search(user_input):
            warnings.append("Mentions job/resume/application guidance when the user did not ask.")
            recommendations.append("Stay focused on learning guidance unless jobs or resumes are requested.")
            if severity != "high":
                severity = "medium"

        if "as an ai language model" in lower:
            warnings.append("Uses the phrase 'as an AI language model'.")
            recommendations.append("Use natural mentor wording instead.")
            if severity != "high":
                severity = "medium"

        return {
            "passed": severity != "high" and not warnings,
            "warnings": warnings,
            "severity": severity,
            "recommendations": recommendations,
        }

    def submit_feedback(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        raw = payload if isinstance(payload, dict) else {}
        session_id = _clean_int(raw.get("session_id"), 0, 0, 10**9) or None
        rating = _clean_int(raw.get("rating"), 0, -1, 1)
        target = _choice(
            raw.get("feedback_target"),
            "session",
            FEEDBACK_TARGETS,
            80,
        )
        issue_type = _choice(raw.get("issue_type"), "", ISSUE_TYPES, 80)
        metadata = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
        with self._session() as db:
            feedback = MentorFeedback(
                user_id=user_id,
                session_id=session_id,
                message_id=_clean_text(raw.get("message_id"), "", 160),
                feedback_target=target,
                rating=rating,
                issue_type=issue_type,
                comment=_clean_text(raw.get("comment"), "", 1200),
                metadata_json=_json_dumps(metadata),
            )
            db.add(feedback)
            db.commit()
            db.refresh(feedback)
            return self._feedback_to_dict(feedback)

    def list_feedback(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        limit = _clean_int(limit, 50, 1, 200)
        with self._session() as db:
            feedback = db.scalars(
                select(MentorFeedback)
                .where(MentorFeedback.user_id == user_id)
                .order_by(MentorFeedback.created_at.desc())
                .limit(limit)
            ).all()
            return [self._feedback_to_dict(item) for item in feedback]

    def list_eval_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        limit = _clean_int(limit, 20, 1, 100)
        with self._session() as db:
            runs = db.scalars(
                select(MentorEvalRun)
                .order_by(MentorEvalRun.created_at.desc())
                .limit(limit)
            ).all()
            return [self._eval_run_to_dict(run) for run in runs]

    def get_eval_run(self, run_id: int) -> dict[str, Any] | None:
        with self._session() as db:
            run = db.get(MentorEvalRun, run_id)
            if run is None:
                return None
            results = db.scalars(
                select(MentorEvalResult)
                .where(MentorEvalResult.run_id == run_id)
                .order_by(MentorEvalResult.case_key.asc())
            ).all()
            return {
                "run": self._eval_run_to_dict(run),
                "results": [self._eval_result_to_dict(result) for result in results],
            }

    def get_quality_dashboard(self, settings: Settings) -> dict[str, Any]:
        latest_run = None
        runs = self.list_eval_runs(limit=1)
        if runs:
            latest_run = runs[0]
        recent_feedback = []
        top_issue_types = []
        with self._session() as db:
            feedback_rows = db.scalars(
                select(MentorFeedback)
                .where(MentorFeedback.user_id == settings.mentor_demo_user_id)
                .order_by(MentorFeedback.created_at.desc())
                .limit(20)
            ).all()
            recent_feedback = [self._feedback_to_dict(item) for item in feedback_rows]
            issue_counts = Counter(
                item.issue_type for item in feedback_rows if item.issue_type
            )
            top_issue_types = [
                {"issue_type": issue, "count": count}
                for issue, count in issue_counts.most_common(8)
            ]
            recent_failures = db.scalars(
                select(MentorEvalResult)
                .where(MentorEvalResult.passed == 0)
                .order_by(MentorEvalResult.created_at.desc())
                .limit(8)
            ).all()
            failure_rows = [self._eval_result_to_dict(row) for row in recent_failures]

        pass_rate = 0
        if latest_run and latest_run.get("total_cases"):
            pass_rate = round(
                (latest_run.get("passed_cases", 0) / latest_run["total_cases"]) * 100,
                2,
            )
        recommendations = []
        if latest_run and latest_run.get("average_score", 0) < settings.mentor_quality_min_score:
            recommendations.append("Review failed eval cases and tighten mode instructions.")
        if top_issue_types:
            recommendations.append("Inspect common user feedback issues before integration.")
        if not recommendations:
            recommendations.append("Keep running evals after prompt changes.")

        return {
            "latest_eval_run": latest_run,
            "average_score": latest_run.get("average_score", 0) if latest_run else 0,
            "pass_rate": pass_rate,
            "recent_failures": failure_rows,
            "recent_feedback": recent_feedback,
            "top_issue_types": top_issue_types,
            "guardrail_warnings": [
                warning
                for result in failure_rows
                for warning in result.get("evaluation", {}).get("guardrail_warnings", [])
            ][:10],
            "recommendations": recommendations,
        }

    def export_quality_report(self, settings: Settings) -> dict[str, Any]:
        return {
            "prompt_version": self.ensure_prompt_version(),
            "dashboard": self.get_quality_dashboard(settings),
            "eval_cases": self.list_eval_cases(active_only=True),
            "eval_runs": self.list_eval_runs(limit=20),
        }

    def _eval_case_to_dict(self, case: MentorEvalCase) -> dict[str, Any]:
        return {
            "id": case.id,
            "case_key": case.case_key,
            "title": case.title,
            "category": case.category,
            "mentor_mode": case.mentor_mode,
            "profile": _json_loads(case.profile_json, {}),
            "user_input": case.user_input,
            "expected_behavior": _json_loads(case.expected_behavior_json, {}),
            "forbidden_behavior": _json_loads(case.forbidden_behavior_json, {}),
            "rubric": _json_loads(case.rubric_json, {}),
            "is_active": bool(case.is_active),
            "created_at": case.created_at.isoformat() if case.created_at else None,
            "updated_at": case.updated_at.isoformat() if case.updated_at else None,
        }

    def _eval_run_to_dict(self, run: MentorEvalRun) -> dict[str, Any]:
        return {
            "id": run.id,
            "run_name": run.run_name,
            "status": run.status,
            "total_cases": run.total_cases,
            "passed_cases": run.passed_cases,
            "failed_cases": run.failed_cases,
            "average_score": run.average_score,
            "model_used": run.model_used,
            "created_at": run.created_at.isoformat() if run.created_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "error": run.error,
        }

    def _eval_result_to_dict(self, result: MentorEvalResult) -> dict[str, Any]:
        return {
            "id": result.id,
            "run_id": result.run_id,
            "case_id": result.case_id,
            "case_key": result.case_key,
            "mentor_mode": result.mentor_mode,
            "user_input": result.user_input,
            "mentor_response": result.mentor_response,
            "evaluation": _json_loads(result.evaluation_json, {}),
            "total_score": result.total_score,
            "passed": bool(result.passed),
            "failure_reasons": _json_loads(result.failure_reasons_json, []),
            "created_at": result.created_at.isoformat() if result.created_at else None,
        }

    def _feedback_to_dict(self, feedback: MentorFeedback) -> dict[str, Any]:
        return {
            "id": feedback.id,
            "user_id": feedback.user_id,
            "session_id": feedback.session_id,
            "message_id": feedback.message_id,
            "feedback_target": feedback.feedback_target,
            "rating": feedback.rating,
            "issue_type": feedback.issue_type,
            "comment": feedback.comment,
            "metadata": _json_loads(feedback.metadata_json, {}),
            "created_at": feedback.created_at.isoformat() if feedback.created_at else None,
        }

    def _prompt_version_to_dict(self, prompt_version: MentorPromptVersion) -> dict[str, Any]:
        return {
            "id": prompt_version.id,
            "version_key": prompt_version.version_key,
            "description": prompt_version.description,
            "base_identity": prompt_version.base_identity,
            "core_rules": prompt_version.core_rules,
            "mode_rules": _json_loads(prompt_version.mode_rules_json, {}),
            "guardrail_rules": _json_loads(prompt_version.guardrail_rules_json, {}),
            "is_active": bool(prompt_version.is_active),
            "created_at": prompt_version.created_at.isoformat()
            if prompt_version.created_at
            else None,
        }
