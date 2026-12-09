from __future__ import annotations

import json
import logging
import re
from typing import Protocol

from openai import OpenAI

from backend.app.core.config import Settings
from backend.app.models.resume import (
    OptimizedCertification,
    OptimizedEducation,
    OptimizedExperience,
    OptimizedProject,
    OptimizedResume,
    ResumeRequest,
)

logger = logging.getLogger(__name__)


class ResumeOptimizer(Protocol):
    def optimize(self, payload: ResumeRequest) -> tuple[OptimizedResume, bool]:
        ...


class AzureOpenAIResumeOptimizer:
    def __init__(self, settings: Settings) -> None:
        if not settings.resume_ai_configured:
            raise ValueError("Azure OpenAI is not configured.")
        self.model = settings.resume_ai_model
        self.client = OpenAI(
            api_key=settings.resume_ai_api_key,
            base_url=settings.resume_ai_base_url,
        )

    def optimize(self, payload: ResumeRequest) -> tuple[OptimizedResume, bool]:
        instructions = (
            "You are a senior technical resume writer and ATS optimization expert. "
            "Rewrite the provided resume content for ATS screening using concise, professional language, "
            "strong action verbs, and recruiter-friendly bullet points. "
            "Only use facts present in the input. Do not invent employers, dates, locations, achievements, metrics, or technologies. "
            "If a detail is missing, omit it instead of guessing. "
            "Return polished JSON that exactly matches the requested schema. "
            "Keep the summary to 2-3 lines. "
            "For each experience or project, provide 2-4 bullets."
        )

        response = self.client.responses.parse(
            model=self.model,
            instructions=instructions,
            input=json.dumps(payload.model_dump(mode="json"), indent=2),
            text_format=OptimizedResume,
        )

        parsed = None
        for output in response.output:
            if getattr(output, "type", None) != "message":
                continue
            for item in output.content:
                if getattr(item, "type", None) == "output_text" and getattr(item, "parsed", None):
                    parsed = item.parsed
                    break
            if parsed:
                break

        if parsed is None:
            raise ValueError("Azure OpenAI did not return structured resume content.")

        return parsed, True


class FallbackResumeOptimizer:
    def optimize(self, payload: ResumeRequest) -> tuple[OptimizedResume, bool]:
        headline = payload.title or (payload.experience[0].role if payload.experience else "Technology Professional")
        summary = _fallback_summary(payload.summary, headline)
        experience = [
            OptimizedExperience(
                company=item.company,
                role=item.role,
                location=item.location,
                dates=item.dates,
                bullets=_description_to_bullets(item.description, default_prefix="Delivered"),
            )
            for item in payload.experience
        ]
        projects = [
            OptimizedProject(
                name=item.name,
                technologies=item.technologies,
                dates=item.dates,
                bullets=_description_to_bullets(item.description, default_prefix="Built"),
            )
            for item in payload.projects
        ]
        education = [
            OptimizedEducation(
                degree=item.degree,
                university=item.university,
                location=item.location,
                dates=item.dates,
            )
            for item in payload.education
        ]
        certifications = [
            OptimizedCertification(name=item.name, issuer=item.issuer, dates=item.dates)
            for item in payload.certifications
        ]

        optimized = OptimizedResume(
            headline=headline,
            summary=summary,
            skills=payload.skills,
            experience=experience,
            projects=projects,
            education=education,
            certifications=certifications,
        )
        return optimized, False


class HybridResumeOptimizer:
    """Use Azure OpenAI when configured, otherwise fall back to deterministic formatting."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.fallback = FallbackResumeOptimizer()
        self.azure = None
        if settings.resume_ai_configured:
            try:
                self.azure = AzureOpenAIResumeOptimizer(settings)
            except Exception as exc:  # pragma: no cover - configuration failure path
                logger.warning("Azure OpenAI client initialization failed: %s", exc)

    def optimize(self, payload: ResumeRequest) -> tuple[OptimizedResume, bool]:
        if self.azure is None:
            return self.fallback.optimize(payload)

        try:
            optimized, used_ai = self.azure.optimize(payload)
            # The professional title is explicitly approved by the user and
            # must not be expanded or rewritten by the AI optimizer.
            if payload.title:
                optimized.headline = payload.title
            return optimized, used_ai
        except Exception as exc:
            logger.exception("Azure OpenAI optimization failed. Falling back to rule-based formatting: %s", exc)
            return self.fallback.optimize(payload)


_STRONG_VERBS = {
    "built",
    "designed",
    "developed",
    "implemented",
    "delivered",
    "optimized",
    "automated",
    "deployed",
    "created",
    "led",
    "improved",
    "engineered",
    "analyzed",
    "collaborated",
    "managed",
    "streamlined",
}


def _fallback_summary(summary: str, headline: str) -> str:
    text = re.sub(r"\s+", " ", summary).strip()
    if text:
        return text
    return f"Results-driven {headline} focused on building ATS-ready resumes, real-world projects, and job-ready technical profiles."


def _description_to_bullets(description: str, default_prefix: str) -> list[str]:
    if not description:
        return [f"{default_prefix} high-impact work aligned with business and technical requirements."]

    raw_chunks = re.split(r"[\n•]+|(?<=[.!?])\s+", description)
    bullets: list[str] = []

    for chunk in raw_chunks:
        sentence = re.sub(r"\s+", " ", chunk).strip(" -\t\r\n")
        if not sentence:
            continue
        sentence = sentence.rstrip(".")
        if not sentence:
            continue
        first_word = sentence.split()[0].casefold()
        if first_word not in _STRONG_VERBS:
            sentence = f"{default_prefix} {sentence[0].lower() + sentence[1:] if len(sentence) > 1 else sentence.lower()}"
        sentence = sentence[0].upper() + sentence[1:]
        bullets.append(sentence)

    if not bullets:
        bullets.append(f"{default_prefix} impactful technical work with a focus on delivery quality.")

    return bullets[:4]
