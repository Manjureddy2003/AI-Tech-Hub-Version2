from __future__ import annotations

import re
from typing import Literal, List

from pydantic import BaseModel, Field, field_validator, model_validator


_MAILTO_RE = re.compile(r"\[([^\]]+)\]\(mailto:[^)]+\)", re.IGNORECASE)


def _strip_mailto(value: str) -> str:
    if not value:
        return value
    match = _MAILTO_RE.fullmatch(value.strip())
    return match.group(1).strip() if match else value.strip()


def _clean_list(values: List[str]) -> List[str]:
    seen = set()
    cleaned: List[str] = []
    for value in values:
        item = str(value).strip()
        if not item:
            continue
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item)
    return cleaned


def _infer_skill_category(skill: str) -> str:
    value = skill.casefold()
    if any(keyword in value for keyword in ["python", "java", "javascript", "typescript", "sql", "c++", "c#", "go", "golang", "r "]):
        return "Programming Languages"
    if any(keyword in value for keyword in ["llm", "rag", "langchain", "prompt", "openai", "azure openai", "agent", "vector", "embedding"]):
        return "Generative AI"
    if any(keyword in value for keyword in ["tensorflow", "pytorch", "keras", "scikit", "hugging face", "transformer", "opencv"]):
        return "AI/ML Frameworks & Libraries"
    if any(keyword in value for keyword in ["nlp", "computer vision", "deep learning", "machine learning", "time series"]):
        return "Machine Learning Areas"
    if any(keyword in value for keyword in ["azure", "aws", "gcp", "ec2", "mysql", "postgres", "mongodb", "sqlite", "database"]):
        return "Cloud & Databases"
    if any(keyword in value for keyword in ["react", "html", "css", "tailwind", "frontend", "next.js", "vue"]):
        return "Frontend"
    if any(keyword in value for keyword in ["git", "github", "docker", "streamlit", "jupyter", "colab", "vscode", "bitbucket", "power bi"]):
        return "Tools & Platforms"
    if any(keyword in value for keyword in ["windows", "linux", "macos", "ubuntu"]):
        return "Operating Systems"
    if any(keyword in value for keyword in ["communication", "problem solving", "stakeholder", "time management", "leadership", "collaboration"]):
        return "Soft Skills"
    return "Technical Skills"


def _infer_skill_groups(skills: List[str]) -> List["SkillGroup"]:
    ordered: dict[str, list[str]] = {}
    for skill in _clean_list(skills):
        category = _infer_skill_category(skill)
        ordered.setdefault(category, []).append(skill)
    return [SkillGroup(category=category, items=items) for category, items in ordered.items()]


def _clean_skill_groups(groups: List["SkillGroup"]) -> List["SkillGroup"]:
    cleaned_groups: List[SkillGroup] = []
    seen_categories = set()
    for group in groups:
        category = str(group.category).strip()
        items = _clean_list(group.items)
        if not category or not items:
            continue
        key = category.casefold()
        if key in seen_categories:
            for existing in cleaned_groups:
                if existing.category.casefold() == key:
                    existing.items = _clean_list([*existing.items, *items])
                    break
            continue
        seen_categories.add(key)
        cleaned_groups.append(SkillGroup(category=category, items=items))
    return cleaned_groups


class SkillGroup(BaseModel):
    category: str = Field(..., min_length=1, max_length=120)
    items: List[str] = Field(default_factory=list)

    @field_validator("items")
    @classmethod
    def clean_items(cls, value: List[str]) -> List[str]:
        return _clean_list(value)


class ExperienceItem(BaseModel):
    company: str = Field(..., min_length=1, max_length=120)
    role: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=4000)
    location: str = Field(default="", max_length=120)
    dates: str = Field(default="", max_length=120)


class ProjectItem(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="", max_length=3000)
    technologies: List[str] = Field(default_factory=list)
    dates: str = Field(default="", max_length=120)

    @field_validator("technologies")
    @classmethod
    def clean_technologies(cls, value: List[str]) -> List[str]:
        return _clean_list(value)


class EducationItem(BaseModel):
    degree: str = Field(..., min_length=1, max_length=180)
    university: str = Field(..., min_length=1, max_length=180)
    location: str = Field(default="", max_length=120)
    dates: str = Field(default="", max_length=120)


class CertificationItem(BaseModel):
    name: str = Field(..., min_length=1, max_length=180)
    issuer: str = Field(default="", max_length=180)
    dates: str = Field(default="", max_length=120)


class CustomSectionItem(BaseModel):
    id: str = Field(..., min_length=1, max_length=80)
    title: str = Field(..., min_length=1, max_length=120)
    content: str = Field(default="", max_length=4000)


class ResumeRequest(BaseModel):
    template_id: str = Field(default="classic-ats", max_length=120)
    output_format: Literal["docx_pdf", "latex_pdf", "both"] = "docx_pdf"
    verify_ats: bool = True
    content_locked: bool = False
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=40)
    location: str = Field(default="", max_length=120)
    linkedin: str = Field(default="", max_length=220)
    github: str = Field(default="", max_length=220)
    title: str = Field(default="", max_length=120)
    summary: str = Field(default="", max_length=2000)
    skills: List[str] = Field(default_factory=list)
    skill_groups: List[SkillGroup] = Field(default_factory=list)
    experience: List[ExperienceItem] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)
    education: List[EducationItem] = Field(default_factory=list)
    certifications: List[CertificationItem] = Field(default_factory=list)
    custom_sections: List[CustomSectionItem] = Field(default_factory=list)
    section_order: List[str] = Field(default_factory=list)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return _strip_mailto(value)

    @field_validator("skills")
    @classmethod
    def clean_skills(cls, value: List[str]) -> List[str]:
        return _clean_list(value)

    @field_validator("section_order")
    @classmethod
    def clean_section_order(cls, value: List[str]) -> List[str]:
        return _clean_list(value)

    @model_validator(mode="after")
    def normalize_skill_structure(self) -> "ResumeRequest":
        self.skill_groups = _clean_skill_groups(self.skill_groups)
        if self.skill_groups:
            self.skills = _clean_list([item for group in self.skill_groups for item in group.items])
        else:
            self.skills = _clean_list(self.skills)
            self.skill_groups = _infer_skill_groups(self.skills)
        return self


class OptimizedExperience(BaseModel):
    company: str
    role: str
    location: str = ""
    dates: str = ""
    bullets: List[str] = Field(default_factory=list)

    @field_validator("bullets")
    @classmethod
    def clean_bullets(cls, value: List[str]) -> List[str]:
        return _clean_list(value)


class OptimizedProject(BaseModel):
    name: str
    technologies: List[str] = Field(default_factory=list)
    dates: str = ""
    bullets: List[str] = Field(default_factory=list)

    @field_validator("technologies")
    @classmethod
    def clean_technologies(cls, value: List[str]) -> List[str]:
        return _clean_list(value)

    @field_validator("bullets")
    @classmethod
    def clean_bullets(cls, value: List[str]) -> List[str]:
        return _clean_list(value)


class OptimizedEducation(BaseModel):
    degree: str
    university: str
    location: str = ""
    dates: str = ""


class OptimizedCertification(BaseModel):
    name: str
    issuer: str = ""
    dates: str = ""


class OptimizedResume(BaseModel):
    headline: str = ""
    summary: str = ""
    skills: List[str] = Field(default_factory=list)
    experience: List[OptimizedExperience] = Field(default_factory=list)
    projects: List[OptimizedProject] = Field(default_factory=list)
    education: List[OptimizedEducation] = Field(default_factory=list)
    certifications: List[OptimizedCertification] = Field(default_factory=list)

    @field_validator("skills")
    @classmethod
    def clean_skills(cls, value: List[str]) -> List[str]:
        return _clean_list(value)


class GeneratedResumeResponse(BaseModel):
    request_id: str
    used_ai: bool
    pdf_generation_mode: str
    expires_in_seconds: int
    pdf_url: str = ""
    docx_url: str = ""
    pptx_url: str = ""
    tex_url: str = ""
    ats_report: dict | None = None
    selected_template_id: str = "classic-ats"
    selected_template_name: str = "Classic ATS"
    output_format: str = "docx_pdf"
    warnings: List[str] = Field(default_factory=list)
    template_status: Literal["ready", "not_ready", "missing", "fallback"] = "ready"


class ResumeTemplateInfo(BaseModel):
    id: str
    name: str
    engine: str
    ats_level: str
    best_for: List[str] = Field(default_factory=list)
    output_formats: List[str] = Field(default_factory=list)
    default_section_order: List[str] = Field(default_factory=list)
    is_ready: bool = False
    status: Literal["ready", "not_ready", "missing", "fallback"] = "missing"
    reason: str = ""


class ResumeTemplatesResponse(BaseModel):
    templates: List[ResumeTemplateInfo] = Field(default_factory=list)
    recommended_template_id: str = "classic-ats"


class ParsedResumeData(BaseModel):
    name: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=40)
    location: str = Field(default="", max_length=120)
    linkedin: str = Field(default="", max_length=220)
    github: str = Field(default="", max_length=220)
    title: str = Field(default="", max_length=120)
    summary: str = Field(default="", max_length=2000)
    skills: List[str] = Field(default_factory=list)
    skill_groups: List[SkillGroup] = Field(default_factory=list)
    experience: List[ExperienceItem] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)
    education: List[EducationItem] = Field(default_factory=list)
    certifications: List[CertificationItem] = Field(default_factory=list)
    custom_sections: List[CustomSectionItem] = Field(default_factory=list)
    section_order: List[str] = Field(default_factory=list)

    @field_validator("email")
    @classmethod
    def clean_parsed_email(cls, value: str) -> str:
        return _strip_mailto(value)

    @field_validator("skills")
    @classmethod
    def clean_parsed_skills(cls, value: List[str]) -> List[str]:
        return _clean_list(value)

    @field_validator("section_order")
    @classmethod
    def clean_parsed_section_order(cls, value: List[str]) -> List[str]:
        return _clean_list(value)

    @model_validator(mode="after")
    def normalize_skill_structure(self) -> "ParsedResumeData":
        self.skill_groups = _clean_skill_groups(self.skill_groups)
        if self.skill_groups:
            self.skills = _clean_list([item for group in self.skill_groups for item in group.items])
        else:
            self.skills = _clean_list(self.skills)
            self.skill_groups = _infer_skill_groups(self.skills)
        return self


class ParsedResumeResponse(BaseModel):
    used_ai: bool
    source_type: str
    filename: str
    parsed_resume: ParsedResumeData
    warnings: List[str] = Field(default_factory=list)
