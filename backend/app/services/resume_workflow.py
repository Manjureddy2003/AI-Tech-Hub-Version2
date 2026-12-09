from __future__ import annotations

import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any

from openai import OpenAI
from pydantic import BaseModel, Field

from backend.app.core.config import Settings
from backend.app.models.job_agent import (
    JobRequirementAnalysis,
    ResumeChangeSuggestion,
    ResumeFieldEvidence,
    ResumeFinalizeRequest,
    ResumeFinalizeResponse,
    ResumeIngestResponse,
    ResumeOptimizationTarget,
    ResumeProfileAnalysis,
    ResumeScoreCategory,
    ResumeSuggestionRequest,
    ResumeSuggestionResponse,
    ResumeValidationReport,
    ResumeVerificationRequest,
    ResumeVerificationResponse,
)
from backend.app.models.resume import ParsedResumeData
from backend.app.services.resume_parser import HybridResumeParser, _extract_text

logger = logging.getLogger(__name__)

_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
_ALLOWED_CHANGE_PATHS = {
    "title",
    "summary",
    "skills",
    "section_order",
}
_ACTION_VERBS = {
    "built", "created", "delivered", "designed", "developed", "engineered", "implemented",
    "improved", "integrated", "led", "managed", "optimized", "resolved", "streamlined", "tested",
}


class _EvidenceAnalysisOutput(BaseModel):
    evidence_fields: list[ResumeFieldEvidence] = Field(default_factory=list)
    profile_analysis: ResumeProfileAnalysis = Field(default_factory=ResumeProfileAnalysis)


class _SuggestionOutput(BaseModel):
    requirements: JobRequirementAnalysis = Field(default_factory=JobRequirementAnalysis)
    suggestions: list[ResumeChangeSuggestion] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class ResumeWorkflowService:
    """Evidence and decision layer around the existing parser and renderer models."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.parser = HybridResumeParser(settings)
        self.model = settings.resume_ai_model
        self.ai: OpenAI | None = None
        if settings.resume_ai_configured:
            self.ai = OpenAI(
                api_key=settings.resume_ai_api_key,
                base_url=settings.resume_ai_base_url,
            )

    def ingest(self, filename: str, content: bytes) -> ResumeIngestResponse:
        extension = Path(filename).suffix.lower()
        parsed, used_ai, parser_warnings = self.parser.parse(filename, content)
        extracted_text = ""
        if extension not in _IMAGE_EXTENSIONS:
            try:
                extracted_text = _extract_text(filename, content)
            except Exception as exc:
                logger.warning("Resume text extraction failed after parsing: %s", exc)

        extraction_quality = _extraction_quality(extracted_text, parsed, used_ai)
        warnings = list(parser_warnings)
        if extraction_quality < 0.25:
            warnings.append(
                "Extraction quality is low. Verify every red or amber field, or upload a clearer PDF/DOCX file."
            )

        evidence = _default_evidence(parsed, extracted_text, "ai_vision" if extension in _IMAGE_EXTENSIONS and used_ai else "ai_parser" if used_ai else "basic_parser")
        profile = _basic_profile(parsed)
        advanced_ai_succeeded = False
        if self.ai is not None:
            try:
                enriched = self._analyze_evidence(parsed, extracted_text, extension)
                evidence = _merge_evidence(evidence, enriched.evidence_fields, parsed)
                profile = enriched.profile_analysis
                advanced_ai_succeeded = True
            except Exception as exc:
                logger.exception("Azure OpenAI evidence analysis failed: %s", exc)
                warnings.append(_azure_failure_warning(exc, self.model))
                used_ai = False

        return ResumeIngestResponse(
            workflow_id=str(uuid.uuid4()),
            filename=filename,
            source_type=extension.lstrip("."),
            extraction_quality=extraction_quality,
            extraction_method="azure_openai" if used_ai else "basic_parser_with_azure_evidence" if advanced_ai_succeeded else "basic_parser",
            ai_available=bool(self.ai is not None and advanced_ai_succeeded),
            parsed_resume=parsed,
            evidence_fields=evidence,
            profile_analysis=profile,
            warnings=warnings,
        )

    def extract_text_for_storage(self, filename: str, content: bytes) -> str:
        if Path(filename).suffix.lower() in _IMAGE_EXTENSIONS:
            return ""
        try:
            return _extract_text(filename, content)
        except Exception:
            return ""

    def verify(self, payload: ResumeVerificationRequest) -> ResumeVerificationResponse:
        current_values = _flatten_resume(payload.verified_resume)
        evidence_by_path = {item.field_path: item.model_copy(deep=True) for item in payload.evidence_fields}
        merged: list[ResumeFieldEvidence] = []
        for path, value in current_values.items():
            item = evidence_by_path.get(path) or ResumeFieldEvidence(field_path=path)
            clean_value = _display_value(value)
            if item.value != clean_value:
                item.value = clean_value
                item.source_text = item.source_text or clean_value
                item.confidence = 1.0
                item.verified = True
                item.extraction_method = "user_confirmed"
            item.required = _is_required_path(path)
            merged.append(item)

        unresolved = [
            item.field_path
            for item in merged
            if item.required and (not item.value.strip() or (item.confidence < 0.75 and not item.verified))
        ]
        return ResumeVerificationResponse(
            workflow_id=payload.workflow_id,
            verified_resume=payload.verified_resume,
            evidence_fields=merged,
            unresolved_required_fields=unresolved,
            can_continue=not unresolved,
        )

    def suggest(self, payload: ResumeSuggestionRequest) -> ResumeSuggestionResponse:
        if self.ai is None:
            return ResumeSuggestionResponse(
                workflow_id=payload.workflow_id,
                ai_available=False,
                message=(
                    "Azure OpenAI is not configured. Your verified resume is safe, but advanced evidence-based suggestions are unavailable. "
                    "You can continue without generating changes."
                ),
            )
        if payload.target.mode == "specific_job" and not payload.target.job_description.strip() and payload.target.job_url.strip():
            from backend.app.services.job_agent import JobAgentService

            extracted = JobAgentService(self.settings)._fetch_job_description(payload.target.job_url.strip())
            if not extracted.get("text", "").strip():
                return ResumeSuggestionResponse(
                    workflow_id=payload.workflow_id,
                    ai_available=True,
                    message=extracted.get("warning") or "The job URL did not expose enough text. Paste the complete job description for accurate suggestions.",
                )
            payload = payload.model_copy(deep=True)
            payload.target.job_description = extracted["text"]
            payload.target.target_job_title = payload.target.target_job_title or extracted.get("role_title", "")
            payload.target.target_company = payload.target.target_company or extracted.get("company", "")
        try:
            output = self._generate_suggestions(payload)
        except Exception as exc:
            logger.exception("Azure OpenAI resume suggestion generation failed: %s", exc)
            return ResumeSuggestionResponse(
                workflow_id=payload.workflow_id,
                ai_available=False,
                message=_azure_failure_warning(exc, self.model),
            )

        evidence_corpus = "\n".join(
            item.source_text for item in payload.evidence_fields if item.source_text
        )
        verified_corpus = json.dumps(payload.verified_resume.model_dump(mode="json"), ensure_ascii=False)
        grounded: list[ResumeChangeSuggestion] = []
        seen: set[str] = set()
        for index, suggestion in enumerate(output.suggestions[:18]):
            suggestion.change_id = _unique_change_id(suggestion.change_id, index, seen)
            if not _is_allowed_change_path(suggestion.field_path):
                continue
            citations = [
                text.strip() for text in suggestion.evidence
                if text.strip() and _loosely_supported(text, f"{evidence_corpus}\n{verified_corpus}")
            ]
            suggestion.evidence = citations
            if suggestion.section != "section_order" and not citations:
                suggestion.requires_user_input = True
                suggestion.confidence = min(suggestion.confidence, 0.45)
                suggestion.user_question = suggestion.user_question or "Please confirm the facts needed for this change."
            grounded.append(suggestion)

        return ResumeSuggestionResponse(
            workflow_id=payload.workflow_id,
            ai_available=True,
            requirements=output.requirements,
            suggestions=grounded,
            gaps=output.gaps,
            message=f"Azure OpenAI generated {len(grounded)} evidence-linked changes for review.",
        )

    def finalize(self, payload: ResumeFinalizeRequest) -> ResumeFinalizeResponse:
        final_data = payload.verified_resume.model_dump(mode="python")
        suggestions = {item.change_id: item for item in payload.suggestions}
        approved: list[str] = []
        unsupported: list[str] = []

        for decision in payload.decisions:
            if decision.status == "rejected":
                continue
            suggestion = suggestions.get(decision.change_id)
            if suggestion is None or not _is_allowed_change_path(suggestion.field_path):
                continue
            value = decision.edited_after if decision.status == "edited" else suggestion.after
            if value is None:
                continue
            if decision.status != "edited":
                unsupported.extend(_unsupported_numbers(suggestion.before, value, suggestion.evidence, suggestion.field_path))
            try:
                _set_resume_value(final_data, suggestion.field_path, value)
                approved.append(suggestion.change_id)
            except (IndexError, KeyError, TypeError, ValueError) as exc:
                logger.warning("Rejected invalid resume patch %s: %s", suggestion.change_id, exc)

        final_resume = ParsedResumeData(**final_data)
        added_skills = _new_values(payload.verified_resume.skills, final_resume.skills)
        unsupported.extend(f"Unsupported skill added: {skill}" for skill in added_skills)
        unsupported = _dedupe(unsupported)
        validation = _validate_resume(final_resume, payload.target, unsupported)
        return ResumeFinalizeResponse(
            workflow_id=payload.workflow_id,
            final_resume=final_resume,
            approved_change_ids=approved,
            validation=validation,
            can_generate=validation.factual_status != "blocked" and bool(final_resume.name.strip()),
        )

    def _analyze_evidence(self, parsed: ParsedResumeData, extracted_text: str, extension: str) -> _EvidenceAnalysisOutput:
        prompt = {
            "parsed_resume": parsed.model_dump(mode="json"),
            "extracted_text": extracted_text[:30000],
            "document_type": extension,
        }
        response = self.ai.responses.parse(  # type: ignore[union-attr]
            model=self.model,
            instructions=(
                "You are a resume evidence auditor. Return a field evidence entry for every non-empty scalar/list item in parsed_resume. "
                "Use exact field paths such as name, skills.0, experience.0.role, experience.0.description, projects.0.name. "
                "Copy source_text from extracted_text when available. Never invent source evidence. Confidence must reflect exact support: "
                "0.90-1 exact, 0.70-0.89 clear but normalized, 0.40-0.69 ambiguous, below 0.40 weak. "
                "Mark verified false. Use ai_parser, or ai_vision when document_type is an image. "
                "Also identify realistic target roles and the strongest evidence without making resume recommendations or calculating a score."
            ),
            input=json.dumps(prompt, ensure_ascii=False),
            text_format=_EvidenceAnalysisOutput,
        )
        return _parsed_output(response, _EvidenceAnalysisOutput)

    def _generate_suggestions(self, payload: ResumeSuggestionRequest) -> _SuggestionOutput:
        response = self.ai.responses.parse(  # type: ignore[union-attr]
            model=self.model,
            instructions=(
                "You are a senior technical resume writer and factual auditor. Produce actual before/after resume changes, not generic advice. "
                "Use only facts in verified_resume and evidence_fields. Never invent employers, roles, dates, technologies, projects, metrics or outcomes. "
                "Never add a job-description keyword unless the resume evidence supports it; report unsupported job requirements in gaps. "
                "Allowed field_path values are title, summary, skills, section_order, experience.N.description and projects.N.description. "
                "Skills changes may reorder or remove only; do not add skills. Preserve factual meaning when improving language. "
                "Each non-order change must cite one or more exact evidence strings. If a metric would help, set requires_user_input true, "
                "leave unsupported numbers out of after, and ask one focused question. Produce at most 18 high-value changes."
            ),
            input=json.dumps(payload.model_dump(mode="json"), ensure_ascii=False),
            text_format=_SuggestionOutput,
        )
        return _parsed_output(response, _SuggestionOutput)


def _parsed_output(response: Any, expected: type[BaseModel]) -> Any:
    for output in getattr(response, "output", []):
        if getattr(output, "type", "") != "message":
            continue
        for item in getattr(output, "content", []):
            if getattr(item, "type", "") == "refusal":
                raise ValueError(getattr(item, "refusal", "Model refused the request"))
            parsed = getattr(item, "parsed", None)
            if isinstance(parsed, expected):
                return parsed
    raise ValueError("Azure OpenAI returned no schema-valid structured output.")


def _azure_failure_warning(exc: Exception, deployment: str) -> str:
    message = str(exc)
    lowered = message.casefold()
    if "deploymentnotfound" in lowered or "deployment for this resource does not exist" in lowered:
        return (
            f"Azure OpenAI deployment '{deployment}' was not found on the configured resource. "
            "Create that text-model deployment in Azure AI Foundry or set RESUME_AI_MODEL to its exact deployment name, then restart the backend. "
            "Parsed data was preserved for manual verification."
        )
    if "requested operation is unsupported" in lowered or "unsupported" in lowered:
        return (
            f"Azure OpenAI deployment '{deployment}' does not support Responses API structured outputs. "
            "Use a compatible text deployment such as GPT-4.1 mini instead of a realtime/audio deployment, set RESUME_AI_MODEL, and restart the backend. "
            "Parsed data was preserved for manual verification."
        )
    if "401" in lowered or "authentication" in lowered or "unauthorized" in lowered:
        return "Azure OpenAI authentication failed. Verify that the API key belongs to the configured resource, then restart the backend. Parsed data was preserved."
    if "connection" in lowered or "timeout" in lowered:
        return "Azure OpenAI could not be reached. Check the endpoint, network access and service availability. Parsed data was preserved for manual verification."
    return "Azure OpenAI evidence analysis failed. Check the backend log for the provider error. Parsed data was preserved; AI suggestions are disabled."


def _flatten_resume(resume: ParsedResumeData) -> dict[str, Any]:
    data = resume.model_dump(mode="python")
    result: dict[str, Any] = {}

    def walk(value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                walk(child, f"{path}.{key}" if path else key)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, f"{path}.{index}")
        elif value not in (None, ""):
            result[path] = value

    walk(data, "")
    return result


def _default_evidence(parsed: ParsedResumeData, source: str, method: str) -> list[ResumeFieldEvidence]:
    fields = []
    for path, value in _flatten_resume(parsed).items():
        display = _display_value(value)
        source_line = _best_source_line(display, source) if source else ""
        confidence = _field_confidence(path, display, source, source_line, method)
        fields.append(ResumeFieldEvidence(
            field_path=path,
            value=display,
            confidence=confidence,
            source_text=source_line or (display if method == "ai_vision" else ""),
            extraction_method=method,
            required=_is_required_path(path),
        ))
    return fields


def _field_confidence(path: str, value: str, source: str, source_line: str, method: str) -> float:
    """Estimate confidence from observable evidence instead of fixed parser labels."""
    if not value.strip():
        return 0.0

    value_tokens = [token.casefold() for token in re.findall(r"[A-Za-z0-9+#.]{2,}", value)]
    line_lower = source_line.casefold()
    matched_tokens = sum(token in line_lower for token in value_tokens)
    token_overlap = matched_tokens / max(len(value_tokens), 1)
    exact_match = bool(source and value.casefold() in re.sub(r"\s+", " ", source).casefold())
    format_score = _field_format_score(path, value)

    # Source overlap contributes most of the score. Format and extraction
    # method only refine it, so repeated fields do not receive identical values.
    score = 0.18 + (0.46 * token_overlap) + (0.16 if exact_match else 0.0) + (0.14 * format_score)
    if source_line and len(source_line) <= max(180, len(value) * 3):
        score += 0.04
    if method in {"ai_parser", "ai_vision"}:
        score += 0.06
    if method == "ai_vision" and not source:
        score = 0.42 + (0.22 * format_score) + min(len(value_tokens), 8) * 0.012
    return round(max(0.05, min(score, 0.99)), 2)


def _field_format_score(path: str, value: str) -> float:
    lowered = value.casefold().strip()
    if path == "email":
        return 1.0 if re.fullmatch(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", value) else 0.0
    if path == "phone":
        digit_count = len(re.sub(r"\D+", "", value))
        return 1.0 if 8 <= digit_count <= 15 else 0.2
    if path in {"linkedin", "github"}:
        return 1.0 if path in lowered and ("http" in lowered or ".com" in lowered) else 0.35
    if path.endswith(".dates"):
        return 1.0 if re.search(r"\b(?:19|20)\d{2}\b|present|current", lowered) else 0.25
    if path == "name":
        words = value.split()
        return 1.0 if 2 <= len(words) <= 5 and not re.search(r"\d|@|https?", value) else 0.3
    if path.endswith((".company", ".university")):
        return 0.15 if "not specified" in lowered else 0.85 if len(value.split()) <= 12 else 0.5
    if path.endswith((".role", ".degree", ".name")) or path == "title":
        return 0.85 if 1 <= len(value.split()) <= 14 else 0.45
    if path.startswith("skills."):
        return 0.9 if len(value) <= 60 else 0.35
    return min(1.0, 0.45 + min(len(value.split()), 20) / 40)


def _merge_evidence(base: list[ResumeFieldEvidence], ai_fields: list[ResumeFieldEvidence], parsed: ParsedResumeData) -> list[ResumeFieldEvidence]:
    values = _flatten_resume(parsed)
    ai_map = {item.field_path: item for item in ai_fields}
    merged = []
    for item in base:
        candidate = ai_map.get(item.field_path)
        if candidate and _display_value(values.get(item.field_path)) == candidate.value:
            candidate.required = _is_required_path(candidate.field_path)
            merged.append(candidate)
        else:
            merged.append(item)
    return merged


def _basic_profile(parsed: ParsedResumeData) -> ResumeProfileAnalysis:
    role = parsed.title or (parsed.experience[0].role if parsed.experience else "")
    return ResumeProfileAnalysis(current_role=role, recommended_roles=[role] if role else [])


def _extraction_quality(text: str, parsed: ParsedResumeData, used_ai: bool) -> float:
    populated = sum(bool(value) for value in [parsed.name, parsed.email, parsed.phone, parsed.title, parsed.skills, parsed.experience, parsed.projects, parsed.education])
    coverage = populated / 8
    text_score = min(len(text.strip()) / 1800, 1.0) if text else (0.75 if used_ai else 0.0)
    return round((coverage * 0.6) + (text_score * 0.4), 2)


def _display_value(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value or "").strip()


def _is_required_path(path: str) -> bool:
    return path == "name" or bool(re.fullmatch(r"(?:experience|projects|education)\.\d+\.(?:role|company|name|degree|university)", path))


def _best_source_line(value: str, source: str) -> str:
    tokens = {token.casefold() for token in re.findall(r"[A-Za-z0-9+#.]{3,}", value)}
    best = ""
    best_score = 0
    for line in source.splitlines():
        clean = re.sub(r"\s+", " ", line).strip()
        score = sum(token in clean.casefold() for token in tokens)
        if score > best_score:
            best, best_score = clean, score
    return best[:4000]


def _is_allowed_change_path(path: str) -> bool:
    return path in _ALLOWED_CHANGE_PATHS or bool(re.fullmatch(r"(?:experience|projects)\.\d+\.description", path))


def _unique_change_id(value: str, index: int, seen: set[str]) -> str:
    base = re.sub(r"[^a-z0-9_-]+", "_", (value or f"change_{index + 1}").casefold()).strip("_") or f"change_{index + 1}"
    candidate = base
    suffix = 2
    while candidate in seen:
        candidate = f"{base}_{suffix}"
        suffix += 1
    seen.add(candidate)
    return candidate


def _loosely_supported(citation: str, corpus: str) -> bool:
    clean = re.sub(r"\s+", " ", citation).strip().casefold()
    haystack = re.sub(r"\s+", " ", corpus).casefold()
    if clean in haystack:
        return True
    tokens = [token for token in re.findall(r"[a-z0-9+#.]+", clean) if len(token) > 2]
    return bool(tokens) and sum(token in haystack for token in tokens) / len(tokens) >= 0.7


def _set_resume_value(data: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    cursor: Any = data
    for part in parts[:-1]:
        cursor = cursor[int(part)] if part.isdigit() else cursor[part]
    final = parts[-1]
    if path in {"skills", "section_order"} and not isinstance(value, list):
        raise TypeError(f"{path} must be a list")
    if final.isdigit():
        cursor[int(final)] = value
    else:
        cursor[final] = value


def _unsupported_numbers(before: Any, after: Any, evidence: list[str], path: str) -> list[str]:
    before_numbers = set(re.findall(r"(?<!\w)\d+(?:\.\d+)?%?", _display_value(before)))
    evidence_numbers = set(re.findall(r"(?<!\w)\d+(?:\.\d+)?%?", " ".join(evidence)))
    after_numbers = set(re.findall(r"(?<!\w)\d+(?:\.\d+)?%?", _display_value(after)))
    return [f"{path} introduces unsupported metric {number}" for number in sorted(after_numbers - before_numbers - evidence_numbers)]


def _new_values(before: list[str], after: list[str]) -> list[str]:
    original = {item.casefold() for item in before}
    return [item for item in after if item.casefold() not in original]


def _validate_resume(resume: ParsedResumeData, target: ResumeOptimizationTarget, unsupported: list[str]) -> ResumeValidationReport:
    categories: list[ResumeScoreCategory] = []
    contact_score = 4 if resume.name else 0
    contact_score += 3 if resume.email else 0
    contact_score += 2 if resume.phone else 0
    contact_score += 1 if (resume.linkedin or resume.github) else 0
    categories.append(_category("contact", "Contact and profile links", contact_score, 10, "Name, contact details and verifiable profile links."))

    summary_words = len(resume.summary.split())
    summary_score = 10 if 25 <= summary_words <= 90 and resume.title else 7 if resume.summary else 0
    categories.append(_category("summary", "Summary relevance", summary_score, 10, "A concise summary aligned to a clear headline."))

    descriptions = [item.description for item in resume.experience]
    complete_roles = sum(bool(item.company and item.role and item.dates) for item in resume.experience)
    action_bullets = sum(any(verb in text.casefold().split()[:8] for verb in _ACTION_VERBS) for text in descriptions if text)
    experience_score = min(25, complete_roles * 5 + min(10, action_bullets * 3) + (5 if descriptions else 0))
    categories.append(_category("experience", "Experience quality", experience_score, 25, "Complete roles, dates and action-oriented evidence."))

    all_descriptions = " ".join(descriptions + [item.description for item in resume.projects])
    metrics = len(re.findall(r"\b\d+(?:\.\d+)?%?|\b\d+[kKmM]\+?\b", all_descriptions))
    quantified_score = min(15, metrics * 3)
    categories.append(_category("metrics", "Quantified evidence", quantified_score, 15, f"{metrics} supported numeric result(s) detected."))

    skills_score = min(15, len(resume.skills) + (3 if resume.skill_groups else 0))
    categories.append(_category("skills", "Skills relevance", skills_score, 15, "Deduplicated skills with useful categorization."))

    project_score = min(10, sum(3 + (2 if item.description else 0) for item in resume.projects))
    categories.append(_category("projects", "Projects", project_score, 10, "Named projects with evidence and technologies."))

    education_score = min(5, (3 if resume.education else 0) + (2 if resume.certifications else 0))
    categories.append(_category("education", "Education and certifications", education_score, 5, "Education and relevant credentials."))

    standard_sections = {"experience", "projects", "education", "certifications"}
    ats_score = 10 if not resume.section_order or set(resume.section_order).issubset(standard_sections | {item.id for item in resume.custom_sections}) else 7
    categories.append(_category("ats", "ATS readability", ats_score, 10, "Standard structured sections and extractable text."))

    ats_warnings = []
    if not resume.email:
        ats_warnings.append("Email is missing; continue only if the candidate intentionally omitted it.")
    if not resume.phone:
        ats_warnings.append("Phone number is missing; continue only if the candidate intentionally omitted it.")
    if len(resume.skills) != len({item.casefold() for item in resume.skills}):
        ats_warnings.append("Duplicate skills were detected.")
    content_warnings = []
    if any(len(text.split()) > 70 for text in descriptions):
        content_warnings.append("One or more experience bullets are too long.")
    if len(descriptions) != len({re.sub(r"\s+", " ", text).casefold() for text in descriptions}):
        content_warnings.append("Repeated experience descriptions were detected.")

    score = sum(item.score for item in categories)
    match_score = _job_match_score(resume, target) if target.mode == "specific_job" and target.job_description.strip() else None
    factual_status = "blocked" if unsupported else "needs_review" if ats_warnings else "passed"
    return ResumeValidationReport(
        factual_status=factual_status,
        unsupported_claims=unsupported,
        ats_warnings=ats_warnings,
        content_warnings=content_warnings,
        score=score,
        categories=categories,
        job_match_score=match_score,
    )


def _job_match_score(resume: ParsedResumeData, target: ResumeOptimizationTarget) -> int:
    jd_tokens = {token for token in re.findall(r"[a-z][a-z0-9+#.]{2,}", target.job_description.casefold())}
    corpus = json.dumps(resume.model_dump(mode="json"), ensure_ascii=False).casefold()
    skill_tokens = {token.casefold() for skill in resume.skills for token in re.findall(r"[a-z0-9+#.]+", skill)}
    relevant = {token for token in jd_tokens if token in skill_tokens or token in corpus}
    technical = {token for token in jd_tokens if token in skill_tokens or len(token) >= 5}
    return min(100, round((len(relevant) / max(len(technical), 1)) * 100))


def _category(key: str, label: str, score: int, maximum: int, explanation: str) -> ResumeScoreCategory:
    return ResumeScoreCategory(key=key, label=label, score=max(0, min(score, maximum)), maximum=maximum, explanation=explanation)


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result = []
    for value in values:
        key = value.casefold().strip()
        if key and key not in seen:
            seen.add(key)
            result.append(value.strip())
    return result
