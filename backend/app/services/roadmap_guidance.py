from __future__ import annotations

import logging

from openai import OpenAI

from backend.app.core.config import Settings
from backend.app.models.roadmap import RoadmapEntry

logger = logging.getLogger(__name__)

_WAITING_STATUS = (
    "Agents are working on it. Please come back after we sync the drive again. "
    "Expected waiting period is 7 days."
)

_FALLBACK_GUIDANCE = (
    "Please go through each and every document in order, starting with the roadmap overview and then moving layer by layer. "
    "Take notes, finish the hands-on parts, and reach out to us if anything is not clear while you are learning."
)


class RoadmapGuidanceService:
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
                logger.warning("Roadmap guidance client initialization failed: %s", exc)

    def build_guidance(self, query: str, result: RoadmapEntry | None) -> str:
        if result is None or not result.files:
            return ""

        if self.client is None:
            return _FALLBACK_GUIDANCE

        try:
            file_names = ", ".join(file.name for file in result.files[:10])
            response = self.client.responses.create(
                model=self.settings.text_ai_model,
                instructions=(
                    "You are helping learners use roadmap documents from a career platform. "
                    "Write exactly 2 short sentences. "
                    "Sentence 1 should tell the user to go through the documents in a practical order. "
                    "Sentence 2 should encourage the user to reach out if anything is unclear. "
                    "Keep it warm, simple, and non-technical. "
                    "Do not use bullets, markdown, or headings."
                ),
                input=(
                    f"User query: {query.strip()}\n"
                    f"Roadmap title: {result.title}\n"
                    f"Files: {file_names}"
                ),
            )
            text = (getattr(response, "output_text", "") or "").strip()
            return text or _FALLBACK_GUIDANCE
        except Exception as exc:  # pragma: no cover
            logger.warning("Roadmap guidance generation failed: %s", exc)
            return _FALLBACK_GUIDANCE

    @property
    def waiting_status(self) -> str:
        return _WAITING_STATUS
