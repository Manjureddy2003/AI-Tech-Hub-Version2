from __future__ import annotations

import base64
import json
import logging
import re
from io import BytesIO
from pathlib import Path
from typing import Protocol

from docx import Document
from openai import OpenAI
from pypdf import PdfReader

from backend.app.core.config import Settings
from backend.app.models.resume import CertificationItem, CustomSectionItem, EducationItem, ExperienceItem, ParsedResumeData, ProjectItem

logger = logging.getLogger(__name__)

_SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"}
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
_EMAIL_RE = re.compile(r"[A-Z0-9][A-Z0-9._%+-]*@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
_STANDARD_SECTION_ORDER = ["experience", "projects", "education", "certifications"]
_SECTION_ALIASES = {
    "summary": "summary",
    "profile": "summary",
    "professional summary": "summary",
    "career objective": "summary",
    "objective": "summary",
    "skills": "skills",
    "technical skills": "skills",
    "technologies": "skills",
    "core competencies": "skills",
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment history": "experience",
    "internship": "experience",
    "internships": "experience",
    "projects": "projects",
    "project experience": "projects",
    "academic projects": "projects",
    "education": "education",
    "academic background": "education",
    "educational qualification": "education",
    "educational qualifications": "education",
    "certifications": "certifications",
    "certification": "certifications",
    "certificates": "certifications",
    "licenses": "certifications",
    "achievements": "achievements",
    "awards": "achievements",
    "publications": "publications",
    "languages": "languages",
    "interests": "interests",
    "hobbies": "interests",
}
_KNOWN_SECTION_IDS = {*_STANDARD_SECTION_ORDER, "summary", "skills"}


class ResumeParser(Protocol):
    def parse(self, filename: str, content: bytes) -> tuple[ParsedResumeData, bool, list[str]]:
        ...


class AzureOpenAIResumeParser:
    def __init__(self, settings: Settings) -> None:
        if not settings.resume_ai_configured:
            raise ValueError("Azure OpenAI is not configured.")
        self.model = settings.resume_ai_model
        self.client = OpenAI(
            api_key=settings.resume_ai_api_key,
            base_url=settings.resume_ai_base_url,
        )

    def parse(self, filename: str, content: bytes) -> tuple[ParsedResumeData, bool, list[str]]:
        extension = Path(filename).suffix.lower()
        warnings: list[str] = []

        if extension in _IMAGE_EXTENSIONS:
            parsed = self._parse_image_resume(filename, content)
        else:
            extracted_text = _extract_text(filename, content)
            if not extracted_text.strip():
                if extension == ".pdf":
                    parsed = self._parse_scanned_pdf(filename, content)
                    warnings.append("The PDF had no extractable text, so Azure OpenAI document vision was used. Verify low-confidence fields carefully.")
                else:
                    raise ValueError("No readable text could be extracted from the uploaded resume.")
            else:
                parsed = self._parse_text_resume(filename, extracted_text)

        parsed.section_order = _normalize_section_order(parsed.section_order, parsed.custom_sections)
        if not parsed.section_order:
            warnings.append("Section order could not be inferred, so the default order was used.")
        return parsed, True, warnings

    def _parse_text_resume(self, filename: str, extracted_text: str) -> ParsedResumeData:
        instructions = (
            "You extract resume data into structured JSON for a resume builder form. "
            "Only use facts present in the resume. Do not invent missing fields, dates, companies, technologies, or links. "
            "Prefer concise plain text values. "
            "Put unrecognized extra resume headings into custom_sections. "
            "Return JSON matching the requested schema exactly. "
            "For skills, return a deduplicated list. "
            "For section_order, include any standard sections that appear plus any custom section ids already present in custom_sections. "
            "If a value is missing, return an empty string or empty list."
        )

        response = self.client.responses.parse(
            model=self.model,
            instructions=instructions,
            input=(
                f"Filename: {filename}\n\n"
                "Resume text:\n"
                f"{extracted_text}"
            ),
            text_format=ParsedResumeData,
        )
        parsed = _extract_parsed_model(response, ParsedResumeData, "structured parsed resume data")
        return _recover_text_contacts(parsed, extracted_text)

    def _parse_image_resume(self, filename: str, content: bytes) -> ParsedResumeData:
        extension = Path(filename).suffix.lower()
        mime_type = "image/png" if extension == ".png" else "image/jpeg"
        encoded = base64.b64encode(content).decode("utf-8")

        response = self.client.responses.parse(
            model=self.model,
            instructions=(
                "Extract resume information from the uploaded image into structured JSON for a resume builder form. "
                "Only use information visible in the image. Do not guess hidden or blurry text. "
                "If a field is unreadable or missing, return an empty string or empty list. "
                "Put extra headings into custom_sections."
            ),
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": f"Parse this resume image named {filename}."},
                        {"type": "input_image", "image_url": f"data:{mime_type};base64,{encoded}"},
                    ],
                }
            ],
            text_format=ParsedResumeData,
        )
        return _extract_parsed_model(response, ParsedResumeData, "parsed resume image data")

    def _parse_scanned_pdf(self, filename: str, content: bytes) -> ParsedResumeData:
        encoded = base64.b64encode(content).decode("utf-8")
        response = self.client.responses.parse(
            model=self.model,
            instructions=(
                "Read this scanned resume PDF and extract it into the structured resume schema. "
                "Only use visible facts. Do not guess blurry text, dates, employers, metrics or technologies. "
                "Use empty values for unreadable information and preserve extra headings in custom_sections."
            ),
            input=[{
                "role": "user",
                "content": [
                    {"type": "input_text", "text": f"Parse the scanned resume named {filename}."},
                    {
                        "type": "input_file",
                        "filename": filename,
                        "file_data": f"data:application/pdf;base64,{encoded}",
                    },
                ],
            }],
            text_format=ParsedResumeData,
        )
        return _extract_parsed_model(response, ParsedResumeData, "parsed scanned PDF resume data")


class FallbackResumeParser:
    def parse(self, filename: str, content: bytes) -> tuple[ParsedResumeData, bool, list[str]]:
        extension = Path(filename).suffix.lower()
        warnings: list[str] = []

        if extension in _IMAGE_EXTENSIONS:
            raise ValueError("Image resume parsing requires Azure OpenAI. Please upload a PDF or DOCX, or configure Azure parsing.")

        extracted_text = _extract_text(filename, content)
        if not extracted_text.strip():
            raise ValueError("No readable text could be extracted from the uploaded resume.")

        sections = _split_resume_sections(extracted_text)
        parsed = ParsedResumeData(
            name=_extract_name(extracted_text),
            email=_extract_email(extracted_text),
            phone=_search_match(r"(\+?\d[\d\s().-]{7,}\d)", extracted_text),
            linkedin=_search_line_with("linkedin", extracted_text),
            github=_search_line_with("github", extracted_text),
            title=_extract_title(extracted_text),
            summary=_extract_summary(extracted_text, sections),
            skills=_extract_skills(extracted_text, sections),
            experience=_extract_experience(sections.get("experience", "")),
            projects=_extract_projects(sections.get("projects", "")),
            education=_extract_education(sections.get("education", "")),
            certifications=_extract_certifications(sections.get("certifications", "")),
            custom_sections=_extract_custom_sections(sections),
            section_order=_infer_section_order(sections),
        )

        warnings.append("Using a basic fallback parser. Please review and correct the extracted fields.")
        parsed.section_order = _normalize_section_order(parsed.section_order, parsed.custom_sections)
        return parsed, False, warnings


class HybridResumeParser:
    def __init__(self, settings: Settings) -> None:
        self.fallback = FallbackResumeParser()
        self.azure = None
        if settings.resume_ai_configured:
            try:
                self.azure = AzureOpenAIResumeParser(settings)
            except Exception as exc:  # pragma: no cover - configuration failure path
                logger.warning("Azure OpenAI parser initialization failed: %s", exc)

    def parse(self, filename: str, content: bytes) -> tuple[ParsedResumeData, bool, list[str]]:
        extension = Path(filename).suffix.lower()
        if extension not in _SUPPORTED_EXTENSIONS:
            supported = ", ".join(sorted(_SUPPORTED_EXTENSIONS))
            raise ValueError(f"Unsupported file type. Please upload one of: {supported}.")

        if self.azure is not None:
            try:
                return self.azure.parse(filename, content)
            except Exception as exc:
                logger.exception("Azure resume parsing failed. Falling back to basic parser: %s", exc)

        return self.fallback.parse(filename, content)


def _extract_text(filename: str, content: bytes) -> str:
    extension = Path(filename).suffix.lower()
    if extension == ".pdf":
        reader = PdfReader(BytesIO(content))
        page_texts: list[str] = []
        email_fragments: list[str] = []
        for page in reader.pages:
            page_texts.append(page.extract_text() or "")

            def collect_email_fragments(text: str, *_args: object) -> None:
                email_fragments.extend(_EMAIL_RE.findall(text))

            page.extract_text(visitor_text=collect_email_fragments)

        return _repair_pdf_email_candidates("\n".join(page_texts), email_fragments)
    if extension == ".docx":
        document = Document(BytesIO(content))
        paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
        table_cells = []
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    text = cell.text.strip()
                    if text:
                        table_cells.append(text)
        return "\n".join(paragraphs + table_cells)
    if extension == ".txt":
        return content.decode("utf-8", errors="ignore")
    raise ValueError("This file type needs image-based parsing.")


def _extract_parsed_model(response: object, model_type: type[ParsedResumeData], label: str) -> ParsedResumeData:
    parsed = None
    for output in getattr(response, "output", []):
        if getattr(output, "type", None) != "message":
            continue
        for item in getattr(output, "content", []):
            if getattr(item, "type", None) == "output_text" and getattr(item, "parsed", None):
                parsed = item.parsed
                break
        if parsed:
            break

    if parsed is None:
        raise ValueError(f"Azure OpenAI did not return {label}.")
    if isinstance(parsed, model_type):
        return parsed
    return model_type.model_validate(parsed)


def _repair_pdf_email_candidates(text: str, fragment_emails: list[str]) -> str:
    """Remove icon-font text accidentally joined to an email in the PDF text layer."""
    repaired = text
    candidates = _EMAIL_RE.findall(text)
    for candidate in candidates:
        candidate_key = candidate.casefold()
        exact_suffixes = [
            fragment
            for fragment in fragment_emails
            if candidate_key != fragment.casefold()
            and candidate_key.endswith(fragment.casefold())
        ]
        if exact_suffixes:
            best_match = max(exact_suffixes, key=len)
            repaired = repaired.replace(candidate, best_match)
    return repaired


def _recover_text_contacts(parsed: ParsedResumeData, extracted_text: str) -> ParsedResumeData:
    """Prefer deterministic contact extraction over an AI-transcribed value."""
    email = _extract_email(extracted_text)
    if email:
        parsed.email = email
    return parsed


def _extract_email(text: str) -> str:
    match = _EMAIL_RE.search(text)
    return match.group(0).strip(".,;:|()[]{}<>") if match else ""


def _normalize_section_order(section_order: list[str], custom_sections: list) -> list[str]:
    allowed_custom_ids = [section.id for section in custom_sections]
    if section_order:
        normalized = [section_id for section_id in section_order if section_id in _STANDARD_SECTION_ORDER or section_id in allowed_custom_ids]
        for standard in _STANDARD_SECTION_ORDER:
            if standard not in normalized:
                normalized.append(standard)
        for custom_id in allowed_custom_ids:
            if custom_id not in normalized:
                normalized.append(custom_id)
        return normalized

    return [*_STANDARD_SECTION_ORDER, *allowed_custom_ids]


def _extract_name(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines[:6]:
        if "@" in line or "linkedin" in line.casefold() or "github" in line.casefold():
            continue
        if len(line.split()) >= 2 and len(line) <= 80:
            return line
    return ""


def _extract_title(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    start_index = 1 if _extract_name(text) else 0
    for line in lines[start_index:start_index + 6]:
        lowered = line.casefold()
        if any(keyword in lowered for keyword in ("engineer", "developer", "analyst", "scientist", "manager", "intern", "specialist")):
            return line
    return ""


def _extract_summary(text: str) -> str:
    match = re.search(
        r"(summary|profile|objective)\s*[:\n]+([\s\S]{0,1000}?)(?:\n[A-Z][A-Z\s]{3,}|\Z)",
        text,
        re.IGNORECASE,
    )
    if match:
        summary = re.sub(r"\s+", " ", match.group(2)).strip(" -\n\t")
        return summary[:2000]
    paragraphs = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if len(line.strip()) > 80]
    return paragraphs[0][:2000] if paragraphs else ""


def _extract_skills(text: str) -> list[str]:
    match = re.search(
        r"(skills|technical skills|technologies)\s*[:\n]+([\s\S]{0,600}?)(?:\n[A-Z][A-Z\s]{3,}|\Z)",
        text,
        re.IGNORECASE,
    )
    if not match:
        return []
    raw = match.group(2)
    parts = re.split(r"[,|\n•]+", raw)
    skills = []
    seen = set()
    for part in parts:
        item = re.sub(r"\s+", " ", part).strip(" -:\t")
        if not item or len(item) > 60:
            continue
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        skills.append(item)
    return skills[:25]


def _split_resume_sections(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    current_id = "header"

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        heading = _normalize_heading(line)
        if heading:
            current_id = heading
            sections.setdefault(current_id, [])
            continue

        sections.setdefault(current_id, []).append(line)

    return {
        section_id: "\n".join(lines).strip()
        for section_id, lines in sections.items()
        if "\n".join(lines).strip()
    }


def _normalize_heading(line: str) -> str:
    cleaned = re.sub(r"^[\s•\-\d.)]+|[:\s]+$", "", line).strip()
    if not cleaned or len(cleaned) > 55:
        return ""
    if re.search(r"[@|,]|\d{4}", cleaned):
        return ""

    key = re.sub(r"\s+", " ", cleaned.casefold())
    if key in _SECTION_ALIASES:
        return _SECTION_ALIASES[key]
    if cleaned.isupper() and 1 <= len(cleaned.split()) <= 4:
        return re.sub(r"[^a-z0-9]+", "_", key).strip("_")
    return ""


def _extract_summary(text: str, sections: dict[str, str] | None = None) -> str:
    if sections and sections.get("summary"):
        return re.sub(r"\s+", " ", sections["summary"]).strip()[:2000]

    match = re.search(
        r"(summary|profile|objective)\s*[:\n]+([\s\S]{0,1000}?)(?:\n[A-Z][A-Z\s]{3,}|\Z)",
        text,
        re.IGNORECASE,
    )
    if match:
        summary = re.sub(r"\s+", " ", match.group(2)).strip(" -\n\t")
        return summary[:2000]
    paragraphs = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if len(line.strip()) > 80]
    return paragraphs[0][:2000] if paragraphs else ""


def _extract_skills(text: str, sections: dict[str, str] | None = None) -> list[str]:
    if sections and sections.get("skills"):
        return _split_skill_items(sections["skills"])

    match = re.search(
        r"(skills|technical skills|technologies)\s*[:\n]+([\s\S]{0,600}?)(?:\n[A-Z][A-Z\s]{3,}|\Z)",
        text,
        re.IGNORECASE,
    )
    return _split_skill_items(match.group(2)) if match else []


def _split_skill_items(raw: str) -> list[str]:
    parts = re.split(r"[,|•\n;/]+", raw)
    skills = []
    seen = set()
    for part in parts:
        item = re.sub(r"\s+", " ", part).strip(" -:\t")
        if not item or len(item) > 60:
            continue
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        skills.append(item)
    return skills[:25]


def _extract_certifications(text: str) -> list[CertificationItem]:
    items = []
    seen = set()
    for entry in _section_entries(text):
        cleaned = _clean_entry(entry)
        if not cleaned:
            continue
        name, dates = _split_trailing_dates(cleaned)
        issuer = ""
        issuer_match = re.search(r"\b(?:by|from|issued by)\s+(.+)$", name, re.IGNORECASE)
        if issuer_match:
            issuer = issuer_match.group(1).strip(" -|")
            name = name[:issuer_match.start()].strip(" -|")
        key = name.casefold()
        if not name or key in seen:
            continue
        seen.add(key)
        items.append(CertificationItem(name=name[:180], issuer=issuer[:180], dates=dates[:120]))
    return items


def _extract_education(text: str) -> list[EducationItem]:
    items = []
    seen = set()
    for entry in _section_entries(text):
        cleaned = _clean_entry(entry)
        if not cleaned:
            continue
        degree, dates = _split_trailing_dates(cleaned)
        parts = [part.strip() for part in re.split(r"\s+[|–—-]\s+|,\s+", degree, maxsplit=1) if part.strip()]
        degree = parts[0] if parts else degree
        university = parts[1] if len(parts) > 1 else _guess_university(text, cleaned)
        if not university:
            university = "Institution not specified"
        key = f"{degree}|{university}".casefold()
        if not degree or key in seen:
            continue
        seen.add(key)
        items.append(EducationItem(degree=degree[:180], university=university[:180], dates=dates[:120]))
    return items


def _extract_projects(text: str) -> list[ProjectItem]:
    items = []
    for block in _section_blocks(text):
        lines = [line for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        name, dates = _split_trailing_dates(_clean_entry(lines[0]))
        description = " ".join(_clean_entry(line) for line in lines[1:] if _clean_entry(line))
        if not description and len(lines) == 1:
            description = name
        technologies = _extract_inline_technologies(block)
        if name:
            items.append(ProjectItem(name=name[:160], description=description[:3000], technologies=technologies, dates=dates[:120]))
    return items


def _extract_experience(text: str) -> list[ExperienceItem]:
    items = []
    for block in _section_blocks(text):
        lines = [line for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        heading, dates = _split_trailing_dates(_clean_entry(lines[0]))
        parts = [part.strip() for part in re.split(r"\s+[|–—-]\s+|,\s+", heading, maxsplit=1) if part.strip()]
        role = parts[0] if parts else heading
        company = parts[1] if len(parts) > 1 else "Company not specified"
        description = " ".join(_clean_entry(line) for line in lines[1:] if _clean_entry(line))
        if role:
            items.append(ExperienceItem(company=company[:120], role=role[:120], description=description[:4000], dates=dates[:120]))
    return items


def _extract_custom_sections(sections: dict[str, str]) -> list[CustomSectionItem]:
    custom_sections = []
    for section_id, content in sections.items():
        if section_id in _KNOWN_SECTION_IDS or section_id == "header":
            continue
        title = section_id.replace("_", " ").title()
        custom_sections.append(CustomSectionItem(id=section_id[:80], title=title[:120], content=content[:4000]))
    return custom_sections


def _infer_section_order(sections: dict[str, str]) -> list[str]:
    order = []
    excluded = _KNOWN_SECTION_IDS | {"header"}
    for section_id in sections:
        if section_id in _STANDARD_SECTION_ORDER or section_id not in excluded:
            order.append(section_id)
    return order


def _section_blocks(text: str) -> list[str]:
    if not text.strip():
        return []
    blocks = [block.strip() for block in re.split(r"\n\s*\n+", text) if block.strip()]
    if len(blocks) > 1:
        return blocks

    grouped = []
    current: list[str] = []
    for line in text.splitlines():
        cleaned = line.strip()
        if not cleaned:
            continue
        starts_new = not cleaned.startswith(("•", "-", "*")) and bool(
            re.search(r"\b(19|20)\d{2}\b|present|current", cleaned, re.IGNORECASE)
        )
        if starts_new and current:
            grouped.append("\n".join(current))
            current = [cleaned]
        else:
            current.append(cleaned)
    if current:
        grouped.append("\n".join(current))
    return grouped


def _section_entries(text: str) -> list[str]:
    entries = []
    for block in _section_blocks(text):
        block_lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(block_lines) > 1 and any(line.startswith(("•", "-", "*")) for line in block_lines):
            entries.extend(block_lines)
        else:
            entries.append(" ".join(block_lines))
    return entries


def _clean_entry(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" •-*:\t")


def _split_trailing_dates(value: str) -> tuple[str, str]:
    date_pattern = (
        r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)?\.?\s*"
        r"(?:19|20)\d{2}\s*(?:[-–—]\s*"
        r"(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)?\.?\s*)?"
        r"(?:(?:19|20)\d{2}|Present|Current))?)"
    )
    match = re.search(date_pattern, value, re.IGNORECASE)
    if not match:
        return value.strip(" -|"), ""
    dates = match.group(1).strip()
    name = (value[:match.start()] + value[match.end():]).strip(" -|,")
    return name or value.strip(" -|"), dates


def _guess_university(section_text: str, current_entry: str) -> str:
    lines = [line.strip() for line in section_text.splitlines() if line.strip()]
    try:
        index = lines.index(current_entry)
    except ValueError:
        return ""
    if index + 1 >= len(lines):
        return ""
    next_line = _clean_entry(lines[index + 1])
    if re.search(r"\b(university|college|institute|school|academy)\b", next_line, re.IGNORECASE):
        return next_line
    return ""


def _extract_inline_technologies(text: str) -> list[str]:
    match = re.search(r"(?:technologies|tech stack|tools)\s*[:\-]\s*([^\n]+)", text, re.IGNORECASE)
    return _split_skill_items(match.group(1))[:12] if match else []


def _search_match(pattern: str, text: str) -> str:
    match = re.search(pattern, text)
    return match.group(1 if match.lastindex else 0).strip() if match else ""


def _search_line_with(keyword: str, text: str) -> str:
    for line in text.splitlines():
        cleaned = line.strip()
        if keyword in cleaned.casefold():
            return cleaned
    return ""
