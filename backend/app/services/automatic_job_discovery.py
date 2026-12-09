from __future__ import annotations

import hashlib
import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from html import unescape
from typing import Any
from urllib.parse import urlparse

from backend.app.models.job_discovery import (
    CompanySourceRecord,
    DeterministicMatchResult,
    NormalizedJobPosting,
    RequirementMatchEvidence,
)
from backend.app.models.resume import ParsedResumeData


ATS_HOSTS = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.eu.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "jobs.smartrecruiters.com": "smartrecruiters",
    "myworkdayjobs.com": "workday",
}

KNOWN_SKILLS = [
    "python", "java", "javascript", "typescript", "react", "node.js", "sql", "postgresql",
    "mongodb", "fastapi", "django", "flask", "docker", "kubernetes", "aws", "azure",
    "machine learning", "deep learning", "llm", "generative ai", "rag", "langchain",
    "computer vision", "nlp", "pytorch", "tensorflow", "git", "excel", "tableau", "power bi",
]


def generate_search_queries(
    target_role: str,
    location: str = "",
    skills: list[str] | None = None,
    experience: str = "",
    work_mode: str = "",
    company_category: str = "",
    date_posted: str = "",
) -> list[str]:
    role = _clean(target_role)
    place = _clean(location)
    related = related_role_titles(role, skills or [])
    queries: list[str] = [_clean(f"{role} {place} careers")]
    experience_values = [float(value) for value in re.findall(r"\d+(?:\.\d+)?", experience)]
    if experience_values and max(experience_values) <= 1:
        # Put entry-level variants before generic ATS queries because the
        # discovery query count is deliberately capped in production.
        queries.extend([
            _clean(f'"{role}" {place} fresher jobs'),
            _clean(f'"Junior {role}" {place} jobs'),
            _clean(f'"Associate {role}" {place} jobs'),
            _clean(f'"Graduate {role}" {place} jobs'),
            _clean(f'"Entry Level {role}" {place} jobs'),
        ])
    ats_titles = [role, *related[:4]]
    ats_role_expression = " OR ".join(f'"{title}"' for title in ats_titles)
    for host in [
        "boards.greenhouse.io",
        "jobs.lever.co",
        "jobs.ashbyhq.com",
        "jobs.smartrecruiters.com",
        "myworkdayjobs.com",
    ]:
        queries.append(_clean(f"site:{host} ({ats_role_expression}) {place}"))
    queries.extend([
        _clean(f'"{role}" {place} jobs'),
        _clean(f'"{role}" {place} official career page'),
    ])
    for title in related[:3]:
        queries.append(_clean(f'"{title}" {place} jobs'))
    if work_mode:
        queries.append(_clean(f'"{role}" {place} {work_mode} jobs'))
    if date_posted:
        queries.append(_clean(f'"{role}" {place} recently posted jobs'))
    return _dedupe(queries)


def related_role_titles(role: str, skills: list[str]) -> list[str]:
    text = f"{role} {' '.join(skills)}".casefold()
    if any(term in text for term in ["generative ai", "genai", "llm", "rag", "azure openai"]):
        return [
            "AI Engineer",
            "LLM Engineer",
            "Applied AI Engineer",
            "Machine Learning Engineer",
            "NLP Engineer",
            "Conversational AI Engineer",
            "RAG Developer",
        ]
    if any(term in text for term in ["machine learning", "ml engineer", "pytorch", "tensorflow"]):
        return ["Machine Learning Engineer", "Applied Scientist", "AI Engineer"]
    if any(term in text for term in ["backend", "fastapi", "django", "api"]):
        return ["Backend Engineer", "Python Developer", "API Engineer"]
    if any(term in text for term in ["frontend", "react", "javascript"]):
        return ["Frontend Engineer", "React Developer", "UI Engineer"]
    return []


class ATSConnector(ABC):
    provider = "custom"

    @abstractmethod
    def detect_source(self, url: str) -> bool: ...

    @abstractmethod
    def discover_company(self, url: str, company_hint: str = "") -> CompanySourceRecord: ...

    @abstractmethod
    def normalize_job(self, raw_job: dict[str, Any], source: CompanySourceRecord) -> NormalizedJobPosting: ...

    def verify_job(self, job: NormalizedJobPosting) -> bool:
        return bool(
            job.title
            and job.company_name
            and job.description
            and job.apply_url
            and job.verification_status not in {"closed", "expired", "verification_failed"}
            and (job.valid_through is None or job.valid_through >= datetime.now(timezone.utc))
        )


class GreenhouseConnector(ATSConnector):
    provider = "greenhouse"

    def detect_source(self, url: str) -> bool:
        return "greenhouse.io" in (urlparse(url).hostname or "").casefold()

    def discover_company(self, url: str, company_hint: str = "") -> CompanySourceRecord:
        parts = [part for part in urlparse(url).path.split("/") if part]
        board = parts[0] if parts else ""
        return _source(self.provider, url, board, company_hint or board)

    def normalize_job(self, raw_job: dict[str, Any], source: CompanySourceRecord) -> NormalizedJobPosting:
        offices = raw_job.get("offices") or []
        location = _first(raw_job.get("location", {}).get("name") if isinstance(raw_job.get("location"), dict) else "", *[item.get("name", "") for item in offices if isinstance(item, dict)])
        return _normalized(
            source,
            source_job_id=str(raw_job.get("id") or ""),
            requisition_id=str(raw_job.get("requisition_id") or ""),
            title=str(raw_job.get("title") or ""),
            location=location,
            department=_first(*[item.get("name", "") for item in raw_job.get("departments", []) if isinstance(item, dict)]),
            description=_html_text(str(raw_job.get("content") or raw_job.get("description") or "")),
            apply_url=str(raw_job.get("absolute_url") or raw_job.get("url") or ""),
            published_at=_parse_datetime(raw_job.get("updated_at")),
        )


class LeverConnector(ATSConnector):
    provider = "lever"

    def detect_source(self, url: str) -> bool:
        return "lever.co" in (urlparse(url).hostname or "").casefold()

    def discover_company(self, url: str, company_hint: str = "") -> CompanySourceRecord:
        parts = [part for part in urlparse(url).path.split("/") if part]
        board = parts[0] if parts else ""
        return _source(self.provider, url, board, company_hint or board)

    def normalize_job(self, raw_job: dict[str, Any], source: CompanySourceRecord) -> NormalizedJobPosting:
        categories = raw_job.get("categories") or {}
        lists = raw_job.get("lists") or []
        description_parts = [raw_job.get("descriptionPlain") or raw_job.get("description") or ""]
        description_parts.extend(item.get("content", "") for item in lists if isinstance(item, dict))
        return _normalized(
            source,
            source_job_id=str(raw_job.get("id") or ""),
            title=str(raw_job.get("text") or raw_job.get("title") or ""),
            location=str(categories.get("location") or ""),
            department=str(categories.get("department") or categories.get("team") or ""),
            employment_type=str(categories.get("commitment") or ""),
            description=_html_text(" ".join(description_parts)),
            apply_url=str(raw_job.get("hostedUrl") or raw_job.get("applyUrl") or ""),
            published_at=_parse_datetime(raw_job.get("createdAt")),
        )


class AshbyConnector(ATSConnector):
    provider = "ashby"

    def detect_source(self, url: str) -> bool:
        return "ashbyhq.com" in (urlparse(url).hostname or "").casefold()

    def discover_company(self, url: str, company_hint: str = "") -> CompanySourceRecord:
        parts = [part for part in urlparse(url).path.split("/") if part]
        board = parts[0] if parts else ""
        return _source(self.provider, url, board, company_hint or board)

    def normalize_job(self, raw_job: dict[str, Any], source: CompanySourceRecord) -> NormalizedJobPosting:
        return _normalized(
            source,
            source_job_id=str(raw_job.get("id") or raw_job.get("jobId") or ""),
            title=str(raw_job.get("title") or ""),
            location=str(raw_job.get("location") or ""),
            department=str(raw_job.get("department") or raw_job.get("team") or ""),
            employment_type=str(raw_job.get("employmentType") or ""),
            description=_html_text(str(raw_job.get("descriptionPlain") or raw_job.get("descriptionHtml") or raw_job.get("description") or "")),
            apply_url=str(raw_job.get("jobUrl") or raw_job.get("applyUrl") or ""),
            published_at=_parse_datetime(raw_job.get("publishedAt")),
        )


class SmartRecruitersConnector(AshbyConnector):
    provider = "smartrecruiters"

    def detect_source(self, url: str) -> bool:
        return "smartrecruiters.com" in (urlparse(url).hostname or "").casefold()

    def normalize_job(self, raw_job: dict[str, Any], source: CompanySourceRecord) -> NormalizedJobPosting:
        location = raw_job.get("location") or {}
        location_text = ", ".join(
            str(location.get(key) or "").strip()
            for key in ["city", "region", "country"]
            if str(location.get(key) or "").strip()
        ) if isinstance(location, dict) else str(location or "")
        department = raw_job.get("department") or {}
        function = raw_job.get("function") or {}
        job_ad = raw_job.get("jobAd") or {}
        sections = job_ad.get("sections") or {} if isinstance(job_ad, dict) else {}
        description = " ".join(
            str(sections.get(key, {}).get("text") or "")
            for key in ["companyDescription", "jobDescription", "qualifications", "additionalInformation"]
            if isinstance(sections.get(key), dict)
        )
        return _normalized(
            source,
            source_job_id=str(raw_job.get("id") or ""),
            requisition_id=str(raw_job.get("refNumber") or ""),
            title=str(raw_job.get("name") or raw_job.get("title") or ""),
            location=location_text,
            department=str(department.get("label") or function.get("label") or "") if isinstance(department, dict) else str(department),
            employment_type=str(raw_job.get("typeOfEmployment") or ""),
            description=_html_text(description),
            apply_url=str(raw_job.get("ref") or raw_job.get("applyUrl") or ""),
            published_at=_parse_datetime(raw_job.get("releasedDate") or raw_job.get("createdOn")),
        )


class WorkdayConnector(AshbyConnector):
    provider = "workday"

    def detect_source(self, url: str) -> bool:
        return "myworkdayjobs.com" in (urlparse(url).hostname or "").casefold()


class CustomCareerConnector(AshbyConnector):
    provider = "custom"

    def detect_source(self, url: str) -> bool:
        return urlparse(url).scheme in {"http", "https"}

    def discover_company(self, url: str, company_hint: str = "") -> CompanySourceRecord:
        host = (urlparse(url).hostname or "").removeprefix("www.")
        company = company_hint or (host.split(".")[-2] if "." in host else host)
        return _source(self.provider, url, host, company, confidence=0.72)


CONNECTORS: list[ATSConnector] = [
    GreenhouseConnector(),
    LeverConnector(),
    AshbyConnector(),
    SmartRecruitersConnector(),
    WorkdayConnector(),
    CustomCareerConnector(),
]


def connector_for_url(url: str) -> ATSConnector:
    return next(connector for connector in CONNECTORS if connector.detect_source(url))


def detect_ats_provider(url: str) -> str:
    return connector_for_url(url).provider


def deduplicate_jobs(jobs: list[NormalizedJobPosting]) -> list[NormalizedJobPosting]:
    result: list[NormalizedJobPosting] = []
    indexes: dict[str, int] = {}
    for job in sorted(jobs, key=lambda item: item.source_confidence, reverse=True):
        keys = _dedupe([
            f"{job.ats_provider}:{job.source_job_id}" if job.source_job_id else "",
            _canonical_url(job.apply_url),
            f"{job.company_domain}:{job.normalized_title}:{_clean(job.location).casefold()}",
            hashlib.sha256(_clean(job.description).casefold()[:1500].encode()).hexdigest() if job.description else "",
        ])
        existing_index = next((indexes[key] for key in keys if key in indexes), None)
        if existing_index is not None:
            current = result[existing_index]
            current.additional_source_urls = _dedupe([*current.additional_source_urls, job.source_url, job.apply_url])
            continue
        index = len(result)
        result.append(job)
        for key in keys:
            indexes[key] = index
    return result


def hard_filter_job(
    job: NormalizedJobPosting,
    target_role: str,
    related_titles: list[str] | None = None,
    location: str = "",
    work_mode: str = "",
    experience_min: float | None = None,
    experience_max: float | None = None,
    employment_type: str = "",
) -> bool:
    allowed_titles = [target_role, *(related_titles or [])]
    title = job.normalized_title.casefold()
    if allowed_titles and not any(_title_similarity(title, item.casefold()) >= 0.45 for item in allowed_titles):
        return False
    if location and job.work_mode != "remote":
        requested = _location_tokens(location)
        actual = _location_tokens(job.location)
        if requested and actual and not requested.intersection(actual):
            return False
    if work_mode and job.work_mode != "unknown" and job.work_mode != work_mode.casefold().replace("on-site", "onsite"):
        return False
    if employment_type and job.employment_type and employment_type.casefold().replace("-", "") not in job.employment_type.casefold().replace("-", "").replace("_", ""):
        return False
    if experience_max is not None and job.minimum_experience is not None and job.minimum_experience > experience_max:
        return False
    if experience_min is not None and job.maximum_experience is not None and job.maximum_experience < experience_min:
        return False
    return job.is_active and job.verification_status in {"verified_active", "recently_active"}


def match_resume_to_job(resume: ParsedResumeData, job: NormalizedJobPosting) -> DeterministicMatchResult:
    corpus_entries = _resume_entries(resume)
    corpus = " ".join(corpus_entries).casefold()
    evidence: list[RequirementMatchEvidence] = []
    required_matches = 0
    preferred_matches = 0

    for requirement_type, skills in [("required", job.required_skills), ("preferred", job.preferred_skills)]:
        for skill in skills:
            snippets = [entry for entry in corpus_entries if skill.casefold() in entry.casefold()][:3]
            matched = bool(snippets)
            if requirement_type == "required" and matched:
                required_matches += 1
            if requirement_type == "preferred" and matched:
                preferred_matches += 1
            evidence.append(RequirementMatchEvidence(
                requirement=skill,
                requirement_type=requirement_type,
                match_status="matched" if matched else "not_found",
                resume_evidence=snippets,
                source_sentence=_source_sentence(job, skill),
                confidence=0.96 if matched else 0.88,
            ))

    required_skill_score = round(35 * required_matches / max(len(job.required_skills), 1)) if job.required_skills else 18
    responsibility_hits = sum(1 for item in job.responsibilities if _sentence_overlap(item, corpus) >= 0.18)
    responsibility_score = round(25 * responsibility_hits / max(len(job.responsibilities), 1)) if job.responsibilities else round(25 * _title_similarity(resume.title.casefold(), job.normalized_title.casefold()))
    candidate_years = _resume_years(resume)
    experience_score = 15 if job.minimum_experience is None else 15 if candidate_years >= job.minimum_experience else round(15 * candidate_years / max(job.minimum_experience, 1))
    preferred_score = round(10 * preferred_matches / max(len(job.preferred_skills), 1)) if job.preferred_skills else 5
    location_score = 10 if job.work_mode == "remote" or not resume.location or bool(_location_tokens(resume.location) & _location_tokens(job.location)) else 0
    education_score = 5 if not job.education_requirements else 5 if any(term.casefold() in corpus for term in job.education_requirements) else 0
    breakdown = {
        "required_skills": required_skill_score,
        "responsibility_evidence": responsibility_score,
        "experience_seniority": experience_score,
        "preferred_skills": preferred_score,
        "location_work_mode": location_score,
        "education": education_score,
    }
    missing_required = [item.requirement for item in evidence if item.requirement_type == "required" and item.match_status == "not_found"]
    missing_preferred = [item.requirement for item in evidence if item.requirement_type == "preferred" and item.match_status == "not_found"]
    return DeterministicMatchResult(
        score=min(100, sum(breakdown.values())),
        required_matched=required_matches,
        required_total=len(job.required_skills),
        breakdown=breakdown,
        evidence=evidence,
        match_reasons=[f"Resume evidence found for {item.requirement}" for item in evidence if item.match_status == "matched"][:5],
        missing_required=missing_required,
        missing_preferred=missing_preferred,
    )


def extract_requirements(description: str) -> dict[str, Any]:
    sentences = [item.strip() for item in re.split(r"[\n•]+|(?<=[.!?])\s+", description) if len(item.strip()) >= 12]
    required_sentences = [item for item in sentences if any(term in item.casefold() for term in ["required", "must have", "minimum", "you have", "requirements"])]
    preferred_sentences = [item for item in sentences if any(term in item.casefold() for term in ["preferred", "nice to have", "bonus", "ideally"])]
    responsibility_sentences = [item for item in sentences if any(term in item.casefold() for term in ["responsible", "you will", "design", "build", "develop", "lead", "implement"])]
    required_skills = [skill for skill in KNOWN_SKILLS if any(skill in sentence.casefold() for sentence in required_sentences)]
    preferred_skills = [skill for skill in KNOWN_SKILLS if any(skill in sentence.casefold() for sentence in preferred_sentences)]
    if not required_skills:
        required_skills = [skill for skill in KNOWN_SKILLS if skill in description.casefold()][:12]
    minimum, maximum = _extract_experience(required_sentences)
    education = [item for item in required_sentences if any(term in item.casefold() for term in ["bachelor", "master", "degree", "phd"])]
    return {
        "required_skills": _dedupe(required_skills),
        "preferred_skills": _dedupe(preferred_skills),
        "responsibilities": responsibility_sentences[:12],
        "education_requirements": education[:5],
        "minimum_experience": minimum,
        "maximum_experience": maximum,
        "source_evidence": {
            "required": required_sentences[:12],
            "preferred": preferred_sentences[:12],
            "responsibilities": responsibility_sentences[:12],
        },
    }


def _normalized(source: CompanySourceRecord, **values: Any) -> NormalizedJobPosting:
    description = _clean(str(values.pop("description", "")))
    requirements = extract_requirements(description)
    apply_url = str(values.pop("apply_url", ""))
    title = _clean(str(values.pop("title", "")))
    return NormalizedJobPosting(
        **values,
        title=title,
        normalized_title=_normalize_title(title),
        company_name=source.company_name,
        company_domain=source.company_domain,
        description=description,
        apply_url=apply_url,
        source_url=apply_url,
        career_page_url=source.career_url,
        ats_provider=source.ats_provider,
        source_confidence=source.confidence,
        verification_status="verification_pending",
        **requirements,
    )


def _source(provider: str, url: str, board: str, company: str, confidence: float = 0.96) -> CompanySourceRecord:
    host = (urlparse(url).hostname or "").removeprefix("www.")
    career_url = f"{urlparse(url).scheme}://{urlparse(url).netloc}/{board}" if board else url
    return CompanySourceRecord(
        company_name=_clean(company).replace("-", " ").title(),
        company_domain="" if any(host.endswith(key) for key in ATS_HOSTS) else host,
        career_url=career_url,
        ats_provider=provider,
        board_identifier=board,
        discovered_from=url,
        verification_status="verified_active",
        confidence=confidence,
    )


def _extract_experience(sentences: list[str]) -> tuple[float | None, float | None]:
    for sentence in sentences:
        ranged = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*(?:\+)?\s*years?", sentence, re.I)
        if ranged:
            return float(ranged.group(1)), float(ranged.group(2))
        minimum = re.search(r"(?:minimum of\s*)?(\d+(?:\.\d+)?)\+?\s*years?", sentence, re.I)
        if minimum:
            return float(minimum.group(1)), None
        maximum = re.search(r"up to\s*(\d+(?:\.\d+)?)\s*years?", sentence, re.I)
        if maximum:
            return None, float(maximum.group(1))
    return None, None


def _resume_entries(resume: ParsedResumeData) -> list[str]:
    values = [resume.title, resume.summary, *resume.skills]
    for item in resume.experience:
        values.extend([item.role, item.company, item.description])
    for item in resume.projects:
        values.extend([item.name, item.description, *item.technologies])
    for item in resume.education:
        values.extend([item.degree, item.university])
    return [_clean(item) for item in values if _clean(item)]


def _resume_years(resume: ParsedResumeData) -> float:
    years = []
    for item in resume.experience:
        years.extend(int(value) for value in re.findall(r"(?:19|20)\d{2}", item.dates))
    return float(max(years) - min(years)) if len(years) >= 2 else float(len(resume.experience))


def _source_sentence(job: NormalizedJobPosting, skill: str) -> str:
    return next((sentence for values in job.source_evidence.values() for sentence in values if skill.casefold() in sentence.casefold()), "")


def _parse_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 10_000_000_000 else value, tz=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except ValueError:
        return None


def _normalize_title(value: str) -> str:
    return _clean(value).casefold().replace("software development", "developer").replace("machine learning", "ml").replace("generative ai", "genai")


def _title_similarity(left: str, right: str) -> float:
    left_tokens = set(_normalize_title(left).split()) - {"senior", "junior", "lead", "staff", "principal"}
    right_tokens = set(_normalize_title(right).split()) - {"senior", "junior", "lead", "staff", "principal"}
    return len(left_tokens & right_tokens) / max(len(left_tokens | right_tokens), 1)


def _sentence_overlap(sentence: str, corpus: str) -> float:
    tokens = {token for token in re.findall(r"[a-z][a-z0-9+#.]+", sentence.casefold()) if len(token) > 2}
    return len(tokens & set(corpus.split())) / max(len(tokens), 1)


def _location_tokens(value: str) -> set[str]:
    normalized = value.casefold().replace("bangalore", "bengaluru")
    return {token for token in re.findall(r"[a-z]+", normalized) if token not in {"india", "city", "state"} and len(token) > 2}


def _canonical_url(value: str) -> str:
    parsed = urlparse(value)
    return f"{(parsed.hostname or '').casefold()}{parsed.path.rstrip('/').casefold()}"


def _html_text(value: str) -> str:
    return _clean(unescape(re.sub(r"<[^>]+>", " ", value)))


def _first(*values: Any) -> str:
    return next((_clean(str(value)) for value in values if _clean(str(value))), "")


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result = []
    for value in values:
        clean = _clean(value)
        if clean and clean.casefold() not in seen:
            seen.add(clean.casefold())
            result.append(clean)
    return result
