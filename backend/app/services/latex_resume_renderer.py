from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from backend.app.core.config import Settings
from backend.app.models.resume import OptimizedResume, ResumeRequest
from backend.app.services.contact_links import contact_link_label, normalize_contact_url


class TemplateNotReadyError(ValueError):
    pass


@dataclass(slots=True)
class LatexRenderResult:
    pdf_bytes: bytes
    tex_bytes: bytes


class LatexResumeRenderer:
    def __init__(self, settings: Settings, templates_root: Path) -> None:
        self.settings = settings
        self.templates_root = templates_root

    def render(
        self,
        template_meta: dict[str, Any],
        payload: ResumeRequest,
        optimized: OptimizedResume,
    ) -> LatexRenderResult:
        if not self.settings.enable_latex_resume:
            raise TemplateNotReadyError("LaTeX resume generation is not enabled on this server.")

        template_root = self.templates_root / str(template_meta.get("template_root", "")).strip()
        entrypoint = str(template_meta.get("entrypoint", "main.tex.j2")).strip() or "main.tex.j2"
        template_path = template_root / entrypoint
        if not template_path.exists():
            raise TemplateNotReadyError(f"LaTeX template file is missing: {template_path}")
        if not template_path.read_text(encoding="utf-8", errors="ignore").strip():
            raise TemplateNotReadyError(
                f"LaTeX template is empty. Paste template code into {template_path} before generating this template."
            )
        if shutil.which(self.settings.latex_engine) is None:
            raise TemplateNotReadyError("LaTeX compiler not found. Install Tectonic or disable LaTeX templates.")

        with tempfile.TemporaryDirectory(prefix="resume_latex_") as temp_dir:
            workspace = Path(temp_dir)
            shutil.copytree(template_root, workspace, dirs_exist_ok=True)

            env = Environment(
                loader=FileSystemLoader(str(workspace)),
                undefined=StrictUndefined,
                autoescape=False,
                variable_start_string="<<",
                variable_end_string=">>",
                block_start_string="<%",
                block_end_string="%>",
                comment_start_string="<#",
                comment_end_string="#>",
                trim_blocks=True,
                lstrip_blocks=True,
            )
            env.filters["latex_escape"] = latex_escape
            rendered_tex = env.get_template(entrypoint).render(
                resume=_escaped_resume_context(payload, optimized),
                optimized=_escape_value(optimized.model_dump(mode="json")),
            )
            main_tex = workspace / "main.tex"
            main_tex.write_text(rendered_tex, encoding="utf-8")

            try:
                subprocess.run(
                    _compiler_command(self.settings.latex_engine),
                    cwd=workspace,
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=self.settings.latex_timeout_seconds,
                )
            except subprocess.TimeoutExpired as exc:
                raise TemplateNotReadyError(
                    "LaTeX compilation timed out. If you use MiKTeX, open MiKTeX Console once, "
                    "finish its setup, and install any missing packages before trying again."
                ) from exc
            except FileNotFoundError as exc:
                raise TemplateNotReadyError("LaTeX compiler not found. Install Tectonic or disable LaTeX templates.") from exc
            except subprocess.CalledProcessError as exc:
                details = (exc.stderr or exc.stdout or "").strip()
                message = "LaTeX compilation failed."
                details_lower = details.casefold()
                if "fresh tex installation" in details_lower or "finish the setup" in details_lower:
                    message = "MiKTeX setup is incomplete. Open MiKTeX Console and finish setup before trying again."
                    details = ""
                if details:
                    message = f"{message} {_latex_error_excerpt(details)}"
                raise TemplateNotReadyError(message) from exc

            pdf_path = workspace / "main.pdf"
            if not pdf_path.exists():
                raise TemplateNotReadyError("LaTeX compilation did not produce a PDF.")

            return LatexRenderResult(pdf_bytes=pdf_path.read_bytes(), tex_bytes=main_tex.read_bytes())


def _compiler_command(engine: str) -> list[str]:
    executable_name = Path(engine).stem.casefold()
    if executable_name in {"pdflatex", "xelatex", "lualatex"}:
        return [
            engine,
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-file-line-error",
            "main.tex",
        ]
    return [engine, "main.tex"]


def _latex_error_excerpt(details: str, limit: int = 1200) -> str:
    """Return the useful end of a LaTeX log instead of its startup banner."""
    lines = details.splitlines()
    error_index = next(
        (index for index, line in enumerate(lines) if line.lstrip().startswith("!")),
        None,
    )
    excerpt = "\n".join(lines[error_index:] if error_index is not None else lines[-30:])
    return excerpt[-limit:]


def latex_escape(value: Any) -> str:
    text = str(value or "")
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in text)


def _escaped_resume_context(payload: ResumeRequest, optimized: OptimizedResume) -> dict[str, Any]:
    contacts = [
        {"label": "Email", "value": payload.email, "url": f"mailto:{payload.email}" if payload.email else ""},
        {"label": "Phone", "value": payload.phone, "url": ""},
        {"label": "Location", "value": payload.location, "url": ""},
        {
            "label": contact_link_label("linkedin", payload.linkedin),
            "value": contact_link_label("linkedin", payload.linkedin),
            "url": normalize_contact_url(payload.linkedin),
        },
        {
            "label": contact_link_label("github", payload.github),
            "value": contact_link_label("github", payload.github),
            "url": normalize_contact_url(payload.github),
        },
    ]
    return _escape_value(
        {
            "name": payload.name,
            "email": payload.email,
            "phone": payload.phone,
            "location": payload.location,
            "linkedin": payload.linkedin,
            "github": payload.github,
            "contacts": [contact for contact in contacts if contact["value"]],
            "title": payload.title or optimized.headline,
            "summary": optimized.summary or payload.summary,
            "skills": optimized.skills or payload.skills,
            "skill_groups": [group.model_dump(mode="json") for group in payload.skill_groups],
            "experience": [item.model_dump(mode="json") for item in optimized.experience],
            "projects": [item.model_dump(mode="json") for item in optimized.projects],
            "education": [item.model_dump(mode="json") for item in optimized.education],
            "certifications": [item.model_dump(mode="json") for item in optimized.certifications],
            "custom_sections": [item.model_dump(mode="json") for item in payload.custom_sections],
            "section_order": payload.section_order,
        }
    )


def _escape_value(value: Any) -> Any:
    if isinstance(value, str):
        return latex_escape(value)
    if isinstance(value, list):
        return [_escape_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _escape_value(item) for key, item in value.items()}
    return value
