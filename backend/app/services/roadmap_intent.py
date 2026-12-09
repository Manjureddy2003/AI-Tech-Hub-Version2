from __future__ import annotations

import json
import logging
import re

from openai import OpenAI

from backend.app.core.config import Settings
from backend.app.models.roadmap import RoadmapIntentResponse

logger = logging.getLogger(__name__)

_AMBIGUOUS_FORWARD = re.compile(r"^\s*(forward|forward\s+(developer|engineer))\s*$", re.IGNORECASE)
_AMBIGUOUS_PYTHON_ENGINEER = re.compile(
    r"^\s*(python|phyton|pyhton|pythn)\s+(engineer|engineering)\s*$",
    re.IGNORECASE,
)
_KNOWN_CORRECTIONS = (
    (re.compile(r"\b(forntend|fronted|front\s+end)\b", re.IGNORECASE), "frontend"),
    (re.compile(r"\b(back\s+end)\b", re.IGNORECASE), "backend"),
    (re.compile(r"\b(phyton|pyhton|pythn)\b", re.IGNORECASE), "python"),
    (re.compile(r"\b(javasript|javscript)\b", re.IGNORECASE), "javascript"),
    (re.compile(r"\b(devloper|developper)\b", re.IGNORECASE), "developer"),
    (re.compile(r"\b(data\s+scince|datascience)\b", re.IGNORECASE), "data science"),
)


class RoadmapIntentService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = None
        if settings.text_ai_configured:
            try:
                self.client = OpenAI(
                    api_key=settings.text_ai_api_key,
                    base_url=settings.text_ai_base_url,
                )
            except Exception as exc:  # pragma: no cover
                logger.warning("Roadmap intent client initialization failed: %s", exc)

    def interpret(self, message: str, available_titles: list[str]) -> RoadmapIntentResponse:
        cleaned = re.sub(r"\s+", " ", message).strip()
        if _AMBIGUOUS_FORWARD.fullmatch(cleaned):
            return RoadmapIntentResponse(
                status="clarify",
                question="What did you mean by ‘forward’? Please choose one option:",
                options=["Frontend Developer", "Forward Deployed Engineer", "Something else"],
            )

        if _AMBIGUOUS_PYTHON_ENGINEER.fullmatch(cleaned):
            return RoadmapIntentResponse(
                status="clarify",
                question="Which Python career path do you mean? Please choose one option:",
                options=["Python Developer", "AI Engineer using Python", "Data Engineer using Python"],
            )

        corrected = cleaned
        for pattern, replacement in _KNOWN_CORRECTIONS:
            corrected = pattern.sub(replacement, corrected)

        # Known corrections are safe and do not need a model round-trip.
        if corrected.casefold() != cleaned.casefold():
            return RoadmapIntentResponse(status="clear", normalized_query=corrected)

        if self.client is None:
            return self._fallback(cleaned)

        try:
            response = self.client.responses.create(
                model=self.settings.text_ai_model,
                instructions=(
                    "You interpret short user messages inside a career roadmap search. "
                    "Return JSON only with keys status, normalized_query, question, options. "
                    "status must be clear, clarify, or unknown. Use clear only when one career role, "
                    "technology, or learning roadmap is confidently intended. If a word has multiple "
                    "career meanings, use clarify and ask one short question with 2 or 3 concise options. "
                    "Never silently guess an ambiguous term. Correct obvious spelling mistakes. "
                    "If a phrase combines a technology with a generic role such as engineer or developer "
                    "and it could refer to multiple career paths, ask for clarification. "
                    "Do not claim a roadmap exists; only interpret intent. options must be a JSON array."
                ),
                input=(
                    f"User message: {cleaned}\n"
                    f"Known roadmap titles (reference only): {', '.join(available_titles[:40])}"
                ),
            )
            raw = (getattr(response, "output_text", "") or "").strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE)
            payload = json.loads(raw)
            status = payload.get("status", "unknown")
            if status not in {"clear", "clarify", "unknown"}:
                status = "unknown"
            options = [str(item).strip() for item in payload.get("options", []) if str(item).strip()][:3]
            return RoadmapIntentResponse(
                status=status,
                normalized_query=str(payload.get("normalized_query", "")).strip()[:240],
                question=str(payload.get("question", "")).strip()[:500],
                options=options,
                used_ai=True,
            )
        except Exception as exc:  # pragma: no cover
            logger.warning("Roadmap intent interpretation failed: %s", exc)
            return self._fallback(cleaned)

    @staticmethod
    def _fallback(message: str) -> RoadmapIntentResponse:
        words = re.findall(r"[a-z0-9+#.]+", message.casefold())
        if len(words) <= 1:
            return RoadmapIntentResponse(
                status="clarify",
                question=f"What kind of roadmap did you mean by ‘{message}’? Please add a role or skill, such as Frontend Developer, Python, or Data Science.",
            )
        return RoadmapIntentResponse(status="clear", normalized_query=message)
