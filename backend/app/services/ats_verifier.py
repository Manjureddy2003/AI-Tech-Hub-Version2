from __future__ import annotations

import re
from io import BytesIO
from typing import Any

from pypdf import PdfReader

from backend.app.models.resume import ResumeRequest


def verify_ats_pdf(pdf_bytes: bytes, payload: ResumeRequest, min_score: int = 80) -> dict[str, Any]:
    try:
        reader = PdfReader(BytesIO(pdf_bytes))
        page_texts = [(page.extract_text() or "") for page in reader.pages]
        text = "\n".join(page_texts).strip()
    except Exception:
        return {
            "score": 0,
            "status": "failed",
            "extraction_quality_percent": 0,
            "checks": _empty_checks(),
            "warnings": ["PDF text extraction failed. The file may not be ATS-readable."],
            "summary": "Needs review",
        }

    warnings: list[str] = []
    expected_terms = _expected_terms(payload)
    found_terms = sum(1 for term in expected_terms if term and term.casefold() in text.casefold())
    extraction_quality_percent = round((found_terms / max(len(expected_terms), 1)) * 100)
    if len(text) < 200:
        extraction_quality_percent = min(extraction_quality_percent, 35)
        warnings.append("Very little text could be extracted from the PDF.")

    lowered = text.casefold()
    checks = {
        "email_detected": bool(payload.email and payload.email.casefold() in lowered) or bool(re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)),
        "phone_detected": _digits(payload.phone) in _digits(text) if payload.phone else bool(re.search(r"\+?\d[\d\s().-]{7,}", text)),
        "name_detected": bool(payload.name and payload.name.casefold() in lowered),
        "skills_section_detected": _has_any(lowered, ["skills", "technical skills", "technologies"]),
        "experience_section_detected": _has_any(lowered, ["experience", "work experience", "employment"]),
        "projects_section_detected": _has_any(lowered, ["projects", "project experience"]),
        "education_section_detected": _has_any(lowered, ["education", "academic"]),
    }

    score = 0
    score += round(min(extraction_quality_percent, 100) * 0.30)
    score += round((sum([checks["email_detected"], checks["phone_detected"], checks["name_detected"]]) / 3) * 20)
    required_sections = [
        checks["skills_section_detected"],
        checks["experience_section_detected"] or not payload.experience,
        checks["projects_section_detected"] or not payload.projects,
        checks["education_section_detected"] or not payload.education,
    ]
    score += round((sum(required_sections) / len(required_sections)) * 25)
    keyword_hits = sum(1 for skill in payload.skills[:15] if skill and skill.casefold() in lowered)
    score += round((keyword_hits / max(min(len(payload.skills), 15), 1)) * 15) if payload.skills else 0
    score += 10
    score = max(0, min(100, score))

    if not checks["email_detected"]:
        warnings.append("Email was not detected in extracted PDF text.")
    if not checks["phone_detected"]:
        warnings.append("Phone number was not detected in extracted PDF text.")
    if not checks["skills_section_detected"]:
        warnings.append("Skills section heading was not detected.")
    if payload.experience and not checks["experience_section_detected"]:
        warnings.append("Experience section heading was not detected.")
    if payload.projects and not checks["projects_section_detected"]:
        warnings.append("Projects section heading was not detected.")
    if payload.education and not checks["education_section_detected"]:
        warnings.append("Education section heading was not detected.")

    status = "verified" if score >= min_score and not warnings else "needs_review"
    return {
        "score": score,
        "status": status,
        "extraction_quality_percent": extraction_quality_percent,
        "checks": checks,
        "warnings": warnings,
        "summary": "ATS Verified" if status == "verified" else "Needs review",
    }


def _empty_checks() -> dict[str, bool]:
    return {
        "email_detected": False,
        "phone_detected": False,
        "name_detected": False,
        "skills_section_detected": False,
        "experience_section_detected": False,
        "projects_section_detected": False,
        "education_section_detected": False,
    }


def _digits(value: str) -> str:
    return re.sub(r"\D+", "", value or "")


def _has_any(text: str, values: list[str]) -> bool:
    return any(value in text for value in values)


def _expected_terms(payload: ResumeRequest) -> list[str]:
    terms = [payload.name, payload.email, payload.phone, payload.title]
    terms.extend(payload.skills[:15])
    terms.extend(item.company for item in payload.experience)
    terms.extend(item.role for item in payload.experience)
    terms.extend(item.name for item in payload.projects)
    terms.extend(item.degree for item in payload.education)
    terms.extend(item.university for item in payload.education)
    return [term for term in terms if term]
