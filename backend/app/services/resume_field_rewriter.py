from __future__ import annotations

from openai import OpenAI

from backend.app.core.config import Settings, get_settings


class ResumeFieldRewriter:
    """Generate a reviewable rewrite without changing the approved draft."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def rewrite(self, field_label: str, original: str, context: str = "") -> str:
        if not self.settings.resume_ai_configured:
            raise ValueError("Resume AI is not configured on this server.")

        client = OpenAI(
            api_key=self.settings.resume_ai_api_key,
            base_url=self.settings.resume_ai_base_url,
        )
        instructions = (
            "You are an expert ATS resume writer. Rewrite only the supplied resume field using concise, "
            "professional language and strong action verbs. Preserve every fact exactly. Never invent or infer "
            "metrics, employers, dates, technologies, qualifications, responsibilities, or achievements. "
            "Do not add a heading, explanation, quotation marks, or markdown. Return only the revised field text. "
            "For a professional summary, use 2-3 concise sentences. For experience, project, or custom-section "
            "content, preserve the meaning and return compact resume-ready prose."
        )
        prompt = (
            f"Field: {field_label}\n"
            f"Existing text:\n{original.strip()}\n\n"
            f"Resume context (reference only; do not add unsupported facts):\n{context.strip()}"
        )
        try:
            response = client.responses.create(
                model=self.settings.resume_ai_model,
                instructions=instructions,
                input=prompt,
            )
            rewritten = (getattr(response, "output_text", "") or "").strip()
        except Exception:
            response = client.chat.completions.create(
                model=self.settings.resume_ai_model,
                messages=[
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=700,
            )
            rewritten = (response.choices[0].message.content or "").strip()

        if not rewritten:
            raise ValueError("The configured GPT model did not return a rewrite.")
        return rewritten
