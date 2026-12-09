from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from backend.app.core.config import Settings, get_settings
from backend.app.models.resume import ResumeRequest


class ResumeTemplateRegistry:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.templates_root = settings.template_path.parent / "resume_templates"
        self.registry_path = self.templates_root / "registry.json"

    def get_resume_templates(self) -> list[dict[str, Any]]:
        registry = self._load_registry()
        templates = []
        for template in registry:
            readiness = self.template_is_ready(template)
            templates.append(_public_template(template, readiness))
        return templates

    def get_resume_template(self, template_id: str | None) -> dict[str, Any]:
        clean_id = (template_id or "classic-ats").strip() or "classic-ats"
        registry = self._load_registry()
        for template in registry:
            if template.get("id") == clean_id:
                return template
        for template in registry:
            if template.get("id") == "classic-ats":
                return template
        raise ValueError("Classic ATS template is missing from the resume template registry.")

    def recommend_template(self, payload: ResumeRequest | None = None) -> str:
        if payload is None:
            if self._template_ready_for_use("classic-ats"):
                return "classic-ats"
            if self._template_ready_for_use("experienced-impact"):
                return "experienced-impact"
            return "classic-ats"

        profile_text = " ".join(
            [
                payload.title,
                payload.summary,
                " ".join(payload.skills),
                " ".join(group.category for group in payload.skill_groups),
                " ".join(item.title for item in payload.custom_sections),
                " ".join(item.content for item in payload.custom_sections),
            ]
        ).casefold()

        has_research = any(term in profile_text for term in ["publication", "research", "phd", "thesis", "paper"])
        if has_research and self._template_ready_for_use("academic-cv"):
            return "academic-cv"

        ai_terms = [" ai", "ml", "machine learning", "data", "llm", "deep learning", "generative"]
        if any(term in f" {profile_text}" for term in ai_terms):
            if self.settings.enable_latex_resume and self._template_ready_for_use("modern-ats-latex"):
                return "modern-ats-latex"
            return "classic-ats"

        if payload.experience:
            return "experienced-impact"

        if payload.projects or not payload.experience:
            return "fresher-project-first"

        return "classic-ats"

    def template_is_ready(self, template_meta: dict[str, Any]) -> dict[str, Any]:
        engine = str(template_meta.get("engine", "")).casefold()
        path = self.resolve_template_path(template_meta)

        if engine == "docx":
            if path.exists():
                return {"is_ready": True, "status": "ready", "reason": ""}
            if self.settings.template_path.exists():
                return {
                    "is_ready": True,
                    "status": "ready",
                    "reason": "",
                }
            return {"is_ready": False, "status": "missing", "reason": "DOCX template and fallback resume_template.docx are missing."}

        if engine == "latex":
            if not self.settings.enable_latex_resume:
                return {
                    "is_ready": False,
                    "status": "not_ready",
                    "reason": "LaTeX resume generation is disabled. Set ENABLE_LATEX_RESUME=true in backend/.env and restart the backend.",
                }
            if not path.exists():
                return {"is_ready": False, "status": "missing", "reason": "LaTeX template file is missing."}
            if not path.read_text(encoding="utf-8", errors="ignore").strip():
                return {
                    "is_ready": False,
                    "status": "not_ready",
                    "reason": f"Template code pending. Paste template code into {path.as_posix()}",
                }
            if shutil.which(self.settings.latex_engine) is None:
                return {
                    "is_ready": False,
                    "status": "not_ready",
                    "reason": f"LaTeX compiler '{self.settings.latex_engine}' was not found. Install it or set LATEX_ENGINE to an installed compiler.",
                }
            return {"is_ready": True, "status": "ready", "reason": ""}

        return {"is_ready": False, "status": "missing", "reason": "Unknown template engine."}

    def resolve_template_path(self, template_meta: dict[str, Any]) -> Path:
        template_root = str(template_meta.get("template_root", "")).strip()
        entrypoint = str(template_meta.get("entrypoint", "")).strip()
        return self.templates_root / template_root / entrypoint

    def resolve_docx_template_path(self, template_meta: dict[str, Any]) -> tuple[Path, str, str]:
        engine = str(template_meta.get("engine", "")).casefold()
        if engine != "docx":
            if self.settings.template_path.exists():
                return (
                    self.settings.template_path,
                    "fallback",
                    "DOCX generated with the existing Classic ATS DOCX template.",
                )
            return (
                self.settings.template_path,
                "missing",
                "The Classic ATS DOCX template is missing.",
            )

        readiness = self.template_is_ready(template_meta)
        path = self.resolve_template_path(template_meta)
        if path.exists():
            return path, "ready", ""
        if self.settings.template_path.exists():
            return self.settings.template_path, "ready", ""
        return path, "missing", readiness.get("reason", "DOCX template is missing.")

    def _load_registry(self) -> list[dict[str, Any]]:
        data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        return list(data.get("templates", []))

    def _template_ready_for_use(self, template_id: str) -> bool:
        template = self.get_resume_template(template_id)
        return bool(self.template_is_ready(template).get("is_ready"))


def get_resume_templates(settings: Settings | None = None) -> list[dict[str, Any]]:
    return ResumeTemplateRegistry(settings or get_settings()).get_resume_templates()


def get_resume_template(template_id: str | None, settings: Settings | None = None) -> dict[str, Any]:
    return ResumeTemplateRegistry(settings or get_settings()).get_resume_template(template_id)


def recommend_template(payload: ResumeRequest | None = None, settings: Settings | None = None) -> str:
    return ResumeTemplateRegistry(settings or get_settings()).recommend_template(payload)


def template_is_ready(template_meta: dict[str, Any], settings: Settings | None = None) -> dict[str, Any]:
    return ResumeTemplateRegistry(settings or get_settings()).template_is_ready(template_meta)


def _public_template(template: dict[str, Any], readiness: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": template.get("id", ""),
        "name": template.get("name", ""),
        "engine": template.get("engine", ""),
        "ats_level": template.get("ats_level", ""),
        "best_for": template.get("best_for", []),
        "output_formats": template.get("output_formats", []),
        "default_section_order": template.get("default_section_order", []),
        "is_ready": bool(readiness.get("is_ready")),
        "status": readiness.get("status", "missing"),
        "reason": readiness.get("reason", ""),
    }
