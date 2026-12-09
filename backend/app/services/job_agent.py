from __future__ import annotations

import csv
import ipaddress
import json
import logging
import re
import socket
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html import unescape
from io import BytesIO, StringIO
from pathlib import Path
from typing import Iterable
from urllib.parse import quote_plus, urlencode, urlparse
from urllib.request import Request, urlopen

from docx import Document
from openai import OpenAI
from pypdf import PdfReader

from backend.app.core.config import Settings
from backend.app.models.job_agent import (
    JobFitRequest,
    JobFitResponse,
    JobPosting,
    JobReportRow,
    JobRequirementEvidence,
    JobSearchResponse,
    LikelyScreeningAnswer,
    ResumeRefreshPreviewRequest,
    ResumeRefreshPreviewResponse,
    ResumeAnalysisResponse,
    TailoredBulletSuggestion,
    TailoredResumeExportRequest,
    TailoredSectionPlan,
)
from backend.app.models.resume import CustomSectionItem, ExperienceItem, ParsedResumeData, ProjectItem, ResumeRequest
from backend.app.models.job_discovery import NormalizedJobPosting
from backend.app.services.automatic_job_discovery import (
    connector_for_url,
    extract_requirements,
    generate_search_queries,
    hard_filter_job,
    match_resume_to_job,
    related_role_titles,
)
from backend.app.services.job_source_refresh import fetch_public_ats_jobs
from backend.app.services.resume_builder import GeneratedArtifacts, ResumeGenerationService

logger = logging.getLogger(__name__)

_SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}
_NAVIGATION_NOISE = {
    "careers",
    "career",
    "apply",
    "home",
    "contact",
    "journal",
    "follow",
    "intelligence",
    "privacy",
    "terms",
    "sign in",
    "login",
    "cookie",
    "cookies",
    "subscribe",
    "menu",
    "about",
    "company",
}
_KNOWN_SKILLS = [
    "python",
    "java",
    "javascript",
    "typescript",
    "react",
    "node.js",
    "node",
    "sql",
    "postgresql",
    "postgres",
    "mongodb",
    "mysql",
    "fastapi",
    "django",
    "flask",
    "rest api",
    "microservices",
    "docker",
    "kubernetes",
    "aws",
    "azure",
    "gcp",
    "terraform",
    "ci/cd",
    "git",
    "linux",
    "machine learning",
    "deep learning",
    "data science",
    "pandas",
    "numpy",
    "scikit-learn",
    "tensorflow",
    "pytorch",
    "llm",
    "generative ai",
    "langchain",
    "openai",
    "azure openai",
    "rag",
    "prompt engineering",
    "power bi",
    "tableau",
    "excel",
    "airflow",
    "spark",
    "snowflake",
    "dbt",
    "powerpoint",
    "communication",
    "stakeholder management",
    "leadership",
    "product management",
    "analytics",
]

_DIRECT_ATS_HOST_HINTS = (
    "greenhouse.io",
    "lever.co",
    "myworkdayjobs.com",
    "smartrecruiters.com",
    "ashbyhq.com",
    "icims.com",
    "jobvite.com",
    "workable.com",
)
_AGGREGATOR_HOST_HINTS = (
    "google.com",
    "linkedin.com",
    "indeed.",
    "naukri.com",
    "glassdoor.",
    "ziprecruiter.",
    "foundit.",
    "monster.",
    "shine.com",
    "timesjobs.com",
    "cutshort.io",
    "hirist.",
    "apna.co",
    "jobrapido.",
    "trabajo.",
    "a11yjobs.",
    "instahyre.",
    "bebee.",
    "jooble.",
    "simplyhired.",
)
_INACTIVE_JOB_MARKERS = (
    "this job is no longer available",
    "this position is no longer available",
    "job posting has expired",
    "position has been filled",
    "no longer accepting applications",
    "the job you are looking for is no longer open",
    "this vacancy is closed",
)
_ADJACENT_SKILL_GROUPS = {
    "aws": {"azure", "gcp", "cloud"},
    "azure": {"aws", "gcp", "cloud"},
    "gcp": {"aws", "azure", "cloud"},
    "fastapi": {"django", "flask", "rest api", "python"},
    "django": {"fastapi", "flask", "python", "rest api"},
    "flask": {"fastapi", "django", "python", "rest api"},
    "react": {"javascript", "typescript", "frontend", "next.js"},
    "llm": {"generative ai", "openai", "azure openai", "rag", "langchain", "prompt engineering"},
    "generative ai": {"llm", "openai", "azure openai", "rag", "langchain"},
    "machine learning": {"data science", "deep learning", "pandas", "numpy", "scikit-learn"},
    "sql": {"postgresql", "postgres", "mysql", "database"},
    "docker": {"kubernetes", "ci/cd", "linux"},
}
_ROLE_TITLE_WORDS = [
    "engineer",
    "developer",
    "scientist",
    "analyst",
    "manager",
    "architect",
    "consultant",
    "specialist",
    "lead",
    "designer",
    "administrator",
    "intern",
    "researcher",
]
_TIER_1_HINTS = {
    "anthropic",
    "openai",
    "stripe",
    "google",
    "microsoft",
    "meta",
    "amazon",
    "netflix",
    "uber",
    "airbnb",
    "atlassian",
    "salesforce",
}
_TIER_2_HINTS = {
    "zoho",
    "freshworks",
    "razorpay",
    "flipkart",
    "swiggy",
    "zomato",
    "cred",
    "phonepe",
    "paytm",
}
_STRONG_ACTIONS = (
    "built",
    "developed",
    "designed",
    "implemented",
    "created",
    "delivered",
    "led",
    "improved",
    "optimized",
    "automated",
    "deployed",
    "analyzed",
    "launched",
    "owned",
)


def _extract_text_from_file(filename: str, content: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        try:
            reader = PdfReader(BytesIO(content))
            pages = [page.extract_text() or "" for page in reader.pages]
            return "\n\n".join(p.strip() for p in pages if p.strip())
        except Exception as exc:
            raise ValueError(f"Could not read PDF: {exc}") from exc
    if ext == ".docx":
        try:
            doc = Document(BytesIO(content))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except Exception as exc:
            raise ValueError(f"Could not read DOCX: {exc}") from exc
    if ext == ".txt":
        return content.decode("utf-8", errors="ignore")
    raise ValueError(f"Unsupported file type: {ext}. Please upload a PDF, DOCX, or TXT file.")


_SCORING_RUBRIC = """
RESUME SCORE RUBRIC (add up each section, total = resume_score):

1. Contact & Links (max 10 pts)
   +4  Email present
   +3  Phone present
   +3  LinkedIn or GitHub URL present

2. Professional Summary / Objective (max 10 pts)
   +10 Clear, focused 2-4 line summary/objective present
   +5  Summary present but vague or too long
   +0  No summary at all

3. Work Experience Quality (max 25 pts)
   +10 At least 2 roles with bullet points
   +10 Bullets contain quantified impact (numbers, %, scale, revenue, users, etc.)
   +5  Action verbs used consistently (developed, led, built, improved…)
   -5  Responsibilities only, zero measurable results

4. Skills Section (max 15 pts)
   +10 Dedicated skills section with 8+ relevant technical skills
   +5  Skills mentioned inline but no dedicated section
   +0  Skills missing entirely

5. Education (max 10 pts)
   +10 Degree, institution, and graduation year all present
   +5  Partial info (missing year or institution)
   +0  Education absent

6. Projects / Portfolio (max 15 pts)
   +15 2+ projects with tech stack, links (GitHub/live), and outcomes
   +8  Projects listed but missing links or outcomes
   +0  No projects

7. Certifications / Awards (max 5 pts)
   +5  At least 1 relevant certification or award
   +0  None

8. ATS & Formatting (max 10 pts)
   +5  No images, tables, or columns that break ATS parsers
   +5  Consistent date format, clear section headers

Score = sum of all applicable points above (max 100). Be strict — only award points for content that is ACTUALLY present in the resume text.
"""

_ANALYSIS_INSTRUCTIONS = f"""You are an expert career coach and recruiter AI.
Analyze the given resume text and return a JSON object with exactly these fields:
- name: candidate's full name (string)
- current_role: their most recent job title or inferred primary role (string)
- experience_years: estimated years of experience as a string like "3 years" or "Fresher"
- skills: deduplicated list of top technical and soft skills found (list of strings, max 20)
- education: highest education qualification as a short string
- resume_score: integer 0-100 computed using the rubric below — always the same for the same resume content
- strengths: list of 3-4 specific strengths in this resume (list of strings)
- gaps: list of 3-4 specific gaps or missing elements that weaken the resume (list of strings)
- recommendations: list of 4-5 concrete actionable improvements the candidate should make (list of strings)
- recommended_roles: list of 4-6 specific job titles this candidate is best suited for, ordered by best fit (list of strings)
- summary: 2-3 sentence plain-text summary of this candidate's profile for a recruiter

Rules:
- Be specific and honest — not generic
- Base everything strictly on what is in the resume
- Compute resume_score deterministically using the rubric and return only the schema fields
- Do NOT use markdown bold (**) or any formatting in string values — plain text only
- Return valid JSON only, no other text

{_SCORING_RUBRIC}
"""

_JOB_FIT_POLISH_INSTRUCTIONS = """You are a careful recruiting copilot.
You will receive a deterministic job-fit analysis, a structured resume, and a job description.
You may improve only the narrative quality of these fields while keeping them honest:
- role_summary
- top_match_reasons
- top_risks
- highlight_points
- gap_actions
- tailoring_plan.summary_rewrite_guidance
- recruiter_outreach_draft
- screening_answers
- interview_focus_areas
Never invent skills, employers, projects, dates, or quantified achievements.
Keep the same scoring, same evidence statuses, and same matched vs adjacent vs missing judgments.
Return valid JSON matching the provided base object structure only.
"""

_REFRESH_PREVIEW_INSTRUCTIONS = """You are an expert ATS resume strategist.
You will receive a structured parsed resume and optional resume analysis.
Return valid JSON only with exactly these fields:
- lead_role: short target headline for the refreshed resume
- summary_guide: 2-3 sentence summary rewrite suggestion based only on facts in the resume
- key_skills: list of 6-8 skills to lead with
- improvements: list of 4-6 concrete resume changes
- focus_experiences: list of up to 3 experience/project entries to emphasize first
- missing_prompts: list of polite prompts asking the candidate for missing details that were not detectable
- generated_with_ai: true

Rules:
- Use only facts present in the input
- Do not invent metrics, employers, titles, dates, or skills
- Do not mention that AI is unavailable
- If LinkedIn/GitHub already exist, do not ask to add them
- If summary already exists, improve it rather than asking to add one
- Keep all strings plain text, no markdown
"""


class JobAgentService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._ai_client: OpenAI | None = None
        self._model = settings.resume_ai_model
        self.resume_generation_service = ResumeGenerationService(settings)
        if settings.resume_ai_configured:
            self._ai_client = OpenAI(
                api_key=settings.resume_ai_api_key,
                base_url=settings.resume_ai_base_url,
            )

    def analyze_resume(self, filename: str, content: bytes) -> ResumeAnalysisResponse:
        analysis, _ = self.analyze_resume_with_text(filename, content)
        return analysis

    def analyze_resume_with_text(self, filename: str, content: bytes) -> tuple[ResumeAnalysisResponse, str]:
        if Path(filename).suffix.lower() not in _SUPPORTED_EXTENSIONS:
            raise ValueError("Please upload a PDF, DOCX, or TXT resume file.")

        resume_text = _extract_text_from_file(filename, content)
        if not resume_text.strip():
            raise ValueError("No readable text found in the uploaded file. Please try a different format.")

        if self._ai_client is not None:
            return self._ai_analyze(resume_text), resume_text
        return self._fallback_analyze(resume_text), resume_text

    def _ai_analyze(self, resume_text: str) -> ResumeAnalysisResponse:
        try:
            response = self._ai_client.responses.parse(  # type: ignore[union-attr]
                model=self._model,
                instructions=_ANALYSIS_INSTRUCTIONS,
                input=f"Resume text:\n\n{resume_text[:12000]}",
                text_format=ResumeAnalysisResponse,
            )
            for output in response.output:
                if getattr(output, "type", None) != "message":
                    continue
                for item in output.content:
                    if getattr(item, "type", None) == "refusal":
                        raise ValueError(getattr(item, "refusal", "Resume analysis was refused"))
                    if getattr(item, "parsed", None):
                        return item.parsed
            raise ValueError("Azure OpenAI did not return schema-valid resume analysis.")
        except Exception as exc:
            logger.exception("AI resume analysis failed, using fallback: %s", exc)
            return self._fallback_analyze(resume_text)

    def _fallback_analyze(self, resume_text: str) -> ResumeAnalysisResponse:
        text_lower = resume_text.lower()
        has_linkedin = "linkedin" in text_lower
        has_github = "github" in text_lower
        has_summary = any(keyword in text_lower for keyword in ["summary", "objective", "profile"])
        has_education = any(keyword in text_lower for keyword in ["education", "bachelor", "master", "university", "college", "cgpa"])
        role_guess = "Technology Professional"
        if "intern" in text_lower:
            role_guess = "Intern"
        elif "engineer" in text_lower:
            role_guess = "Engineer"
        elif "developer" in text_lower:
            role_guess = "Developer"

        skills: list[str] = []
        for skill in [
            "python", "java", "javascript", "typescript", "react", "node.js", "sql",
            "machine learning", "deep learning", "aws", "azure", "docker", "git",
            "fastapi", "django", "flask", "mongodb", "postgresql", "data science",
            "llm", "generative ai", "tableau", "power bi", "excel", "c++", "c#",
        ]:
            if skill in text_lower:
                skills.append(skill.title())

        recommended_roles = ["Software Developer", "Backend Developer"]
        if "machine learning" in text_lower or "data science" in text_lower or "llm" in text_lower:
            recommended_roles = ["AI Engineer", "Data Scientist", "ML Engineer"]
        elif "react" in text_lower or "frontend" in text_lower:
            recommended_roles = ["Frontend Developer", "React Developer", "Full Stack Developer"]
        elif "java" in text_lower:
            recommended_roles = ["Java Developer", "Backend Developer", "Full Stack Developer"]

        return ResumeAnalysisResponse(
            name="",
            current_role=role_guess,
            experience_years="Resume detected",
            skills=skills[:15],
            education="Education section found" if has_education else "",
            resume_score=0,
            strengths=[
                "Technical skills are present",
                "Resume was successfully parsed",
            ],
            gaps=[
                item
                for item in [
                    "Quantified achievements are missing or can be strengthened with numbers and measurable impact",
                    None if (has_linkedin or has_github) else "Professional profile links could not be confirmed from the resume",
                    None if has_summary else "Resume summary or objective section is missing or weak",
                ]
                if item
            ],
            recommendations=[],
            recommended_roles=recommended_roles,
            summary="Basic extraction completed. Azure OpenAI analysis is unavailable, so no score or AI recommendations were generated.",
        )

    def search_jobs(
        self,
        role: str,
        location: str,
        experience: str,
        salary_range: str = "",
        company_category: str = "",
        resume_title: str = "",
        resume_skills: list[str] | None = None,
        work_mode: str = "",
        job_type: str = "",
        date_posted: str = "",
        preferred_portals: list[str] | None = None,
        serpapi_key: str | None = None,
        limit: int = 10,
        parsed_resume: ParsedResumeData | None = None,
    ) -> JobSearchResponse:
        key = self.settings.serpapi_key if serpapi_key is None else serpapi_key
        resume_skills = resume_skills or []
        query = f"{role}{f' in {location}' if location else ''}".strip()

        encoded_role = quote_plus(role)
        encoded_location = quote_plus(location) if location else ""
        location_suffix = f" {location}" if location else ""
        exp_param = quote_plus(experience) if experience else ""
        encoded_query = quote_plus(f"{role}{location_suffix}")

        source_urls = {
            "LinkedIn": f"https://www.linkedin.com/jobs/search/?keywords={encoded_role}&location={encoded_location}&f_TPR=r604800",
            "Naukri": f"https://www.naukri.com/{encoded_role.replace('+', '-').lower()}-jobs-in-{encoded_location.replace('+', '-').lower() if encoded_location else 'india'}{'?experience=' + exp_param if exp_param else ''}",
            "Indeed": f"https://indeed.com/jobs?q={encoded_role}&l={encoded_location}&fromage=7",
            "Google Jobs": f"https://www.google.com/search?q={encoded_query}+jobs&ibp=htl;jobs",
            "Internshala": f"https://internshala.com/jobs/{encoded_role.replace('+', '-').lower()}-jobs",
        }

        if key:
            discovery_queries = generate_search_queries(
                role,
                location,
                resume_skills,
                experience,
                work_mode,
                company_category,
                date_posted,
            )
            candidates = self._serpapi_search(
                key,
                discovery_queries,
                location,
                max(limit * 5, 50),
                preferred_portals=preferred_portals,
            )
            candidates = self._expand_custom_company_domains(
                key,
                candidates,
                role=role,
                location=location,
                limit=max(limit * 5, 50),
            )
            candidates = self._expand_official_ats_candidates(
                candidates,
                role=role,
                location=location,
                work_mode=work_mode,
                experience=experience,
                job_type=job_type,
                limit=max(limit * 5, 50),
            )
            jobs = self._verify_job_candidates(
                candidates,
                role=role,
                location=location,
                work_mode=work_mode,
                job_type=job_type,
                experience=experience,
                salary_range=salary_range,
                date_posted=date_posted,
                limit=limit,
            )
            individually_verified_count = len(jobs)
            if len(jobs) < limit:
                jobs = self._add_recently_listed_direct_candidates(
                    jobs,
                    candidates,
                    role=role,
                    location=location,
                    work_mode=work_mode,
                    experience=experience,
                    salary_range=salary_range,
                    date_posted=date_posted,
                    limit=limit,
                )
            discarded_count = max(len(candidates) - len(jobs), 0)
            if jobs:
                jobs = self._apply_company_preference(jobs, company_category)
                jobs = self._rank_jobs_for_resume(jobs, role, resume_title, resume_skills)
                if parsed_resume is not None:
                    jobs = self._apply_evidence_matching(jobs, parsed_resume)
                jobs = _diversify_jobs_by_company(jobs, limit)
                return JobSearchResponse(
                    query=query,
                    location=location,
                    jobs=jobs,
                    total=len(jobs),
                    source_urls=source_urls,
                    verified_count=len(jobs),
                    discarded_count=discarded_count,
                    message=(
                        f"Showing {len(jobs)} active job results for '{role}': "
                        f"{individually_verified_count} individually verified and "
                        f"{len(jobs) - individually_verified_count} recently listed on Google Jobs with a direct company apply link. "
                        f"{discarded_count} stale, unreachable, duplicate or role-mismatched candidates were removed before resume matching."
                    ),
                )

        return JobSearchResponse(
            query=query,
            location=location,
            jobs=[],
            total=0,
            source_urls=source_urls,
            verified_count=0,
            discarded_count=len(candidates) if key else 0,
            message=(
                f"No individually verified active jobs could be fetched right now for '{role}'. External search links are available separately. "
                "Try role and location first, then add strict filters if needed; some official career sites may also block server-side verification."
                if key
                else f"Live discovery is not configured for '{role}'. External portal search links are available separately; add SERPAPI_KEY to discover and verify individual jobs."
            ),
        )

    def filter_jobs_by_experience(
        self,
        jobs: list[JobPosting],
        requested_experience: str,
    ) -> list[JobPosting]:
        if not requested_experience.strip():
            return jobs
        return [
            job
            for job in jobs
            if _experience_filter_matches(
                requested_experience,
                f"{job.title}. {job.experience}. {job.description}",
            )
        ]

    def _add_recently_listed_direct_candidates(
        self,
        verified: list[JobPosting],
        candidates: list[JobPosting],
        role: str,
        location: str,
        work_mode: str,
        experience: str,
        salary_range: str,
        date_posted: str,
        limit: int,
    ) -> list[JobPosting]:
        """Keep direct-link results when a career page blocks re-fetching.

        Google Jobs discovery is not equivalent to fetching the vacancy itself,
        so these records remain visibly marked ``recently_active``. Aggregator
        apply links are never admitted through this fallback.
        """
        results = list(verified)
        seen = {_canonical_job_key(job) for job in results}
        checked_at = datetime.now(timezone.utc).isoformat()

        for candidate in candidates:
            if len(results) >= limit:
                break
            host = (urlparse(candidate.url).hostname or "").casefold()
            if (
                not candidate.title.strip()
                or not candidate.company.strip()
                or not candidate.description.strip()
                or not _is_safe_public_job_url(candidate.url)
                or any(hint in host for hint in _AGGREGATOR_HOST_HINTS)
                or not _role_title_matches(role, candidate.title, candidate.description)
                or (location and not _location_matches(location, candidate.location, candidate.description))
                or (work_mode and not _work_mode_matches(work_mode, candidate.location, candidate.description))
                or (experience and not _experience_filter_matches(experience, f"{candidate.title}. {candidate.description}"))
                or (salary_range and not _salary_filter_matches(salary_range, candidate.salary))
                or (date_posted and not _date_filter_matches(date_posted, candidate.posted_at))
            ):
                continue

            key = _canonical_job_key(candidate)
            if key in seen:
                continue
            seen.add(key)
            candidate.verification_status = "recently_active"
            candidate.verification_reason = (
                f"Recently listed by Google Jobs with a direct company/ATS apply link; "
                f"the destination page could not be independently fetched at {checked_at}"
            )
            candidate.last_verified_at = checked_at
            candidate.source_confidence = max(candidate.source_confidence, 0.78)
            candidate.career_source = candidate.career_source or _career_source_name(candidate.url)
            candidate.ats_provider = candidate.ats_provider or connector_for_url(candidate.url).provider
            requirements = extract_requirements(candidate.description)
            candidate.required_skills = candidate.required_skills or requirements["required_skills"]
            candidate.preferred_skills = candidate.preferred_skills or requirements["preferred_skills"]
            candidate.responsibilities = candidate.responsibilities or requirements["responsibilities"]
            results.append(candidate)

        return results

    def analyze_job_fit(self, payload: JobFitRequest) -> JobFitResponse:
        parsed_resume = payload.parsed_resume
        resume_analysis = payload.resume_analysis or self._derive_analysis_from_parsed_resume(parsed_resume)

        job_text = (payload.job_description or "").strip()
        source_status = "job_description"
        jd_quality_warning = ""
        fetched_title = ""
        fetched_company = ""
        fetched_location = ""
        extracted_text = ""

        if payload.job_url.strip():
            extracted = self._fetch_job_description(payload.job_url.strip())
            extracted_text = extracted["text"]
            source_status = extracted["status"] if not job_text else source_status
            jd_quality_warning = extracted["warning"]
            fetched_title = extracted["role_title"]
            fetched_company = extracted["company"]
            fetched_location = extracted["location"]
            if not job_text:
                job_text = extracted_text
            elif extracted_text:
                job_text = f"{job_text}\n\nAdditional job page context:\n{extracted_text[:4000]}"

        if not job_text:
            return self._manual_jd_response(
                target_role=payload.target_role,
                location=payload.location,
                warning="Paste the job description text for a reliable fit analysis.",
            )

        role_title = _extract_role_title(job_text, payload.target_role or fetched_title)
        company = _extract_company_name(job_text, payload.job_url, fetched_company)
        job_location = payload.location.strip() or _extract_location(job_text, fetched_location)
        role_family = _infer_role_family(role_title or payload.target_role or resume_analysis.current_role)
        role_summary = _build_role_summary(job_text, role_title, company)
        requirements = _extract_requirements(job_text, role_title, payload.target_role)

        if source_status == "needs_manual_jd" or len(requirements) < 3:
            return self._manual_jd_response(
                target_role=role_title or payload.target_role,
                location=job_location,
                warning=jd_quality_warning or "The public URL did not expose enough job-description text. Paste the JD text for a trustworthy fit analysis.",
                company=company,
            )

        candidate_years = _estimate_candidate_years(resume_analysis.experience_years, parsed_resume)
        resume_corpus = _build_resume_corpus(parsed_resume, resume_analysis)
        evidence_map = [
            _score_requirement(requirement, parsed_resume, resume_corpus, candidate_years)
            for requirement in requirements
        ]

        fit_score = _compute_fit_score(evidence_map)
        readiness_score = _compute_readiness_score(parsed_resume, resume_analysis, evidence_map)
        risk_score = _compute_risk_score(fit_score, readiness_score, evidence_map, source_status)
        decision_label = _decision_label(fit_score, readiness_score, risk_score)
        top_match_reasons = _top_match_reasons(evidence_map)
        top_risks = _top_risks(evidence_map, jd_quality_warning)
        highlight_points = _highlight_points(evidence_map, parsed_resume, resume_analysis)
        gap_actions = _gap_actions(evidence_map, parsed_resume, resume_analysis)
        tailoring_plan = _build_tailoring_plan(parsed_resume, resume_analysis, evidence_map, role_title)
        recruiter_outreach_draft = _build_recruiter_outreach(company, role_title, highlight_points)
        screening_answers = _build_screening_answers(company, role_title, highlight_points, gap_actions, decision_label)
        interview_focus_areas = _build_interview_focus_areas(evidence_map, tailoring_plan)
        matched_search_title = _matched_search_title(role_title, role_family, resume_analysis)

        response = JobFitResponse(
            company=company,
            role_title=role_title,
            role_family=role_family,
            role_summary=role_summary,
            location=job_location,
            fit_score=fit_score,
            readiness_score=readiness_score,
            risk_score=risk_score,
            decision_label=decision_label,
            top_match_reasons=top_match_reasons,
            top_risks=top_risks,
            evidence_map=evidence_map,
            highlight_points=highlight_points,
            gap_actions=gap_actions,
            tailoring_plan=tailoring_plan,
            recruiter_outreach_draft=recruiter_outreach_draft,
            screening_answers=screening_answers,
            interview_focus_areas=interview_focus_areas,
            matched_search_title=matched_search_title,
            jd_quality_warning=jd_quality_warning,
            source_status=source_status,
        )
        return self._polish_job_fit_response(response, parsed_resume, resume_analysis, job_text)

    def export_tailored_resume(self, payload: TailoredResumeExportRequest) -> tuple[GeneratedArtifacts, ResumeRequest]:
        resume_request = self._build_tailored_resume_request(payload)
        artifacts = self.resume_generation_service.generate(resume_request)
        return artifacts, resume_request

    def build_resume_refresh_preview(self, payload: ResumeRefreshPreviewRequest) -> ResumeRefreshPreviewResponse:
        analysis = payload.resume_analysis or self._derive_analysis_from_parsed_resume(payload.parsed_resume)
        if self._ai_client is None:
            return self._fallback_refresh_preview(payload.parsed_resume, analysis, payload.target_role)

        try:
            ai_payload = {
                "parsed_resume": payload.parsed_resume.model_dump(mode="json"),
                "resume_analysis": analysis.model_dump(mode="json"),
                "target_role": payload.target_role.strip(),
            }
            response = self._ai_client.responses.create(  # type: ignore[union-attr]
                model=self._model,
                instructions=_REFRESH_PREVIEW_INSTRUCTIONS,
                input=json.dumps(ai_payload, indent=2),
                temperature=0.2,
            )
            raw = (getattr(response, "output_text", "") or "").strip()
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)
            data = json.loads(raw)
            return ResumeRefreshPreviewResponse(**data)
        except Exception as exc:
            logger.warning("AI resume refresh preview failed; using deterministic output: %s", exc)
            return self._fallback_refresh_preview(payload.parsed_resume, analysis, payload.target_role)

    def build_job_report_csv(self, rows: list[JobReportRow]) -> bytes:
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(["Company Name", "Job Title", "Job Link", "Location", "Source", "Application Status", "Applied"])
        for row in rows:
            job_link_cell = _excel_hyperlink(row.job_link, "Apply Here")
            writer.writerow([
                row.company_name,
                row.job_title,
                job_link_cell,
                row.location,
                row.source,
                row.application_status,
                "Yes" if row.applied else "No",
            ])
        return output.getvalue().encode("utf-8")

    def build_job_report_xlsx(self, rows: list[JobReportRow]) -> bytes:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        headers = [
            "Company Name", "Job Title", "Official Apply Link", "Career Page", "Location", "Work Mode", "Experience",
            "Salary", "Required Skills", "Preferred Skills", "Resume Match Score", "Match Reasons",
            "Missing Requirements", "Application Status", "Applied", "Notes",
            "Source", "Posted Date", "Last Verified",
        ]
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Matching Jobs"
        sheet.append(headers)
        header_fill = PatternFill("solid", fgColor="0F172A")
        header_font = Font(color="FFFFFF", bold=True)
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for row in rows:
            sheet.append([
                row.company_name,
                row.job_title,
                "Apply Here",
                "Career Page" if row.career_page else "",
                row.location,
                row.work_mode,
                row.experience,
                row.salary,
                "\n".join(row.required_skills),
                "\n".join(row.preferred_skills),
                row.resume_match_score,
                "\n".join(row.match_reasons),
                "\n".join(row.missing_requirements),
                row.application_status,
                "Yes" if row.applied else "No",
                row.notes,
                row.source,
                row.posted_date,
                row.last_verified,
            ])
            link_cell = sheet.cell(row=sheet.max_row, column=3)
            link_cell.hyperlink = row.job_link
            link_cell.style = "Hyperlink"
            if row.career_page:
                career_cell = sheet.cell(row=sheet.max_row, column=4)
                career_cell.hyperlink = row.career_page
                career_cell.style = "Hyperlink"

        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        widths = [24, 30, 20, 18, 22, 14, 18, 18, 32, 32, 18, 42, 42, 24, 10, 36, 18, 16, 22]
        for index, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(index)].width = width
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.row_dimensions[1].height = 24

        output = BytesIO()
        workbook.save(output)
        return output.getvalue()

    def _serpapi_search(
        self,
        key: str,
        query: str | list[str],
        location: str,
        limit: int,
        preferred_portals: list[str] | None = None,
    ) -> list[JobPosting]:
        jobs: list[JobPosting] = []
        seen: set[str] = set()
        attempts = 0

        queries = [query] if isinstance(query, str) else query
        max_queries = self.settings.job_discovery_max_queries
        for discovery_query in queries[:max_queries]:
            if len(jobs) >= limit or attempts >= max_queries:
                break
            is_ats_site_query = discovery_query.casefold().startswith("site:")
            params = {
                "engine": "google" if is_ats_site_query else "google_jobs",
                "q": discovery_query,
                "hl": "en",
                "api_key": key,
            }
            if not is_ats_site_query:
                params["location"] = location or "India"
            url = f"https://serpapi.com/search.json?{urlencode(params)}"
            attempts += 1

            try:
                req = Request(url, headers={"User-Agent": "Mozilla/5.0"})  # noqa: S310
                with urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as exc:
                logger.warning("SerpAPI request failed: %s", exc)
                continue

            if is_ats_site_query:
                for item in data.get("organic_results", []) or []:
                    link = str(item.get("link") or "").strip()
                    if not link or not _is_safe_public_job_url(link):
                        continue
                    title = _normalize_whitespace(str(item.get("title") or ""))
                    dedupe_key = link.casefold()
                    if dedupe_key in seen:
                        continue
                    seen.add(dedupe_key)
                    jobs.append(
                        JobPosting(
                            title=title,
                            company="",
                            location=location,
                            description=_normalize_whitespace(str(item.get("snippet") or ""))[:360],
                            url=link,
                            source=_career_source_name(link),
                            career_source=_career_source_name(link),
                        )
                    )
                    if len(jobs) >= limit:
                        break
                continue

            for item in data.get("jobs_results", []):
                link, source = _select_best_job_link(item, preferred_portals)
                if not link:
                    continue
                dedupe_key = f"{item.get('company_name','')}::{item.get('title','')}::{link}".casefold()
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                jobs.append(
                    JobPosting(
                        title=item.get("title", ""),
                        company=item.get("company_name", ""),
                        location=item.get("location", location),
                        description=(item.get("description") or "")[:360],
                        url=link,
                        source=source,
                        posted_at=item.get("detected_extensions", {}).get("posted_at", ""),
                        salary=item.get("detected_extensions", {}).get("salary", ""),
                        career_source=_career_source_name(link),
                    )
                )
                if len(jobs) >= limit:
                    break

        return jobs[:limit]

    def _expand_custom_company_domains(
        self,
        key: str,
        candidates: list[JobPosting],
        role: str,
        location: str,
        limit: int,
    ) -> list[JobPosting]:
        expanded = list(candidates)
        seen_urls = {job.url for job in candidates}
        domains: list[str] = []
        for candidate in candidates:
            host = (urlparse(candidate.url).hostname or "").casefold().removeprefix("www.")
            if (
                not host
                or any(hint in host for hint in _DIRECT_ATS_HOST_HINTS)
                or any(hint in host for hint in _AGGREGATOR_HOST_HINTS)
                or host in domains
            ):
                continue
            domains.append(host)
            if len(domains) >= 3:
                break

        related = related_role_titles(role, [])[:4]
        role_expression = " OR ".join(f'"{title}"' for title in [role, *related])
        for host in domains:
            params = {
                "engine": "google",
                "q": f"site:{host} ({role_expression}) {location}",
                "hl": "en",
                "api_key": key,
                "num": 10,
            }
            request_url = f"https://serpapi.com/search.json?{urlencode(params)}"
            try:
                request = Request(request_url, headers={"User-Agent": "Mozilla/5.0"})  # noqa: S310
                with urlopen(request, timeout=20) as response:
                    payload = json.loads(response.read(2_000_000).decode("utf-8"))
            except Exception as exc:
                logger.info("Company career-domain expansion failed for %s: %s", host, exc)
                continue
            for item in payload.get("organic_results", []) or []:
                job_url = str(item.get("link") or "").strip()
                if (
                    not job_url
                    or job_url in seen_urls
                    or (urlparse(job_url).hostname or "").casefold().removeprefix("www.") != host
                    or not _looks_like_individual_job_url(job_url)
                ):
                    continue
                seen_urls.add(job_url)
                expanded.append(JobPosting(
                    title=_normalize_whitespace(str(item.get("title") or "")),
                    company=next((job.company for job in candidates if host in job.url), ""),
                    location=location,
                    description=_normalize_whitespace(str(item.get("snippet") or ""))[:360],
                    url=job_url,
                    source=_career_source_name(job_url),
                    career_source=_career_source_name(job_url),
                ))
                if len(expanded) >= limit:
                    return expanded
        return expanded

    def _expand_official_ats_candidates(
        self,
        candidates: list[JobPosting],
        role: str,
        location: str,
        work_mode: str,
        experience: str,
        job_type: str,
        limit: int,
    ) -> list[JobPosting]:
        expanded = list(candidates)
        seen_urls = {job.url for job in candidates}
        seen_boards: set[tuple[str, str]] = set()
        experience_values = [float(value) for value in re.findall(r"\d+(?:\.\d+)?", experience)]
        experience_min = min(experience_values) if experience_values else None
        experience_max = max(experience_values) if experience_values else None
        related_titles = related_role_titles(role, [])

        for candidate in candidates:
            connector = connector_for_url(candidate.url)
            if connector.provider not in {"greenhouse", "lever", "ashby", "smartrecruiters"}:
                continue
            source = connector.discover_company(candidate.url, candidate.company)
            board_key = (connector.provider, source.board_identifier)
            if not source.board_identifier or board_key in seen_boards:
                continue
            seen_boards.add(board_key)
            try:
                raw_jobs = fetch_public_ats_jobs(source)
            except Exception as exc:
                logger.info("ATS board expansion unavailable for %s: %s", source.career_url, exc)
                continue

            for raw_job in raw_jobs:
                try:
                    normalized = connector.normalize_job(raw_job, source)
                except Exception as exc:
                    logger.debug("ATS job normalization failed for %s: %s", source.career_url, exc)
                    continue
                normalized.verification_status = "recently_active"
                normalized.is_active = connector.verify_job(normalized)
                if not normalized.is_active or not hard_filter_job(
                    normalized,
                    target_role=role,
                    related_titles=related_titles,
                    location=location,
                    work_mode=work_mode,
                    experience_min=experience_min,
                    experience_max=experience_max,
                    employment_type=job_type,
                ):
                    continue
                if normalized.apply_url in seen_urls:
                    continue
                seen_urls.add(normalized.apply_url)
                expanded.append(JobPosting(
                    title=normalized.title,
                    company=normalized.company_name,
                    location=normalized.location,
                    description=normalized.description[:1200],
                    url=normalized.apply_url,
                    source=source.ats_provider.title(),
                    posted_at=normalized.published_at.isoformat() if normalized.published_at else "",
                    work_mode=normalized.work_mode.title() if normalized.work_mode != "unknown" else "",
                    experience=_experience_label(normalized.minimum_experience, normalized.maximum_experience),
                    required_skills=normalized.required_skills,
                    preferred_skills=normalized.preferred_skills,
                    responsibilities=normalized.responsibilities,
                    verification_status="recently_active",
                    career_source=f"{normalized.company_name} careers",
                    verification_reason="Returned by the official public ATS board; individual page verification pending",
                    source_job_id=normalized.source_job_id,
                    requisition_id=normalized.requisition_id,
                    company_domain=normalized.company_domain,
                    career_page_url=normalized.career_page_url,
                    ats_provider=normalized.ats_provider,
                    source_confidence=max(normalized.source_confidence, 0.95),
                    minimum_experience=normalized.minimum_experience,
                    maximum_experience=normalized.maximum_experience,
                ))
                if len(expanded) >= limit:
                    return expanded
        return expanded

    def _verify_job_candidates(
        self,
        candidates: list[JobPosting],
        role: str,
        location: str,
        work_mode: str,
        job_type: str,
        experience: str,
        salary_range: str,
        date_posted: str,
        limit: int,
    ) -> list[JobPosting]:
        if not candidates:
            return []

        verified: list[JobPosting] = []
        seen: set[str] = set()
        worker_count = min(6, len(candidates))
        with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="job_verify") as executor:
            futures = {
                executor.submit(
                    self._verify_job_candidate,
                    candidate,
                    role,
                    location,
                    work_mode,
                    job_type,
                    experience,
                    salary_range,
                    date_posted,
                ): candidate
                for candidate in candidates
            }
            for future in as_completed(futures):
                try:
                    job = future.result()
                except Exception as exc:
                    logger.debug("Job verification failed for %s: %s", futures[future].url, exc)
                    continue
                if job is None:
                    continue
                key = _canonical_job_key(job)
                if key in seen:
                    continue
                seen.add(key)
                verified.append(job)

        verified.sort(key=lambda item: (_posted_recency_score(item.posted_at), item.title.casefold()), reverse=True)
        return verified[:limit]

    def _verify_job_candidate(
        self,
        candidate: JobPosting,
        role: str,
        location: str,
        work_mode: str,
        job_type: str,
        experience: str,
        salary_range: str,
        date_posted: str,
    ) -> JobPosting | None:
        # Greenhouse, Lever, Ashby and SmartRecruiters expose structured public
        # job-board feeds. A record returned by one of those feeds has already
        # been normalized, checked for activity and hard-filtered in
        # _expand_official_ats_candidates. Do not make its acceptance depend on
        # fetching the human-facing HTML page as well: those pages are commonly
        # JavaScript-rendered or block requests from cloud hosting providers.
        #
        # Web-discovered candidates still take the stricter HTML verification
        # path below.
        official_feed_providers = {"greenhouse", "lever", "ashby", "smartrecruiters"}
        if (
            candidate.verification_status == "recently_active"
            and candidate.ats_provider in official_feed_providers
            and candidate.source_confidence >= 0.9
        ):
            if (
                not candidate.title.strip()
                or not candidate.company.strip()
                or not candidate.description.strip()
                or not _is_safe_public_job_url(candidate.url)
                or not _role_title_matches(role, candidate.title, candidate.description)
                or (location and not _location_matches(location, candidate.location, candidate.description))
                or (work_mode and not _work_mode_matches(work_mode, candidate.location, candidate.description))
                or (experience and not _experience_filter_matches(experience, candidate.description))
                or (salary_range and not _salary_filter_matches(salary_range, candidate.salary))
                or (date_posted and not _date_filter_matches(date_posted, candidate.posted_at))
            ):
                return None

            candidate.last_verified_at = datetime.now(timezone.utc).isoformat()
            candidate.verification_status = "verified_active"
            candidate.verification_reason = (
                f"Active record verified through the official public "
                f"{candidate.ats_provider.title()} job-board feed at "
                f"{candidate.last_verified_at}"
            )
            return candidate

        if not _is_safe_public_job_url(candidate.url) or not _resolves_to_public_address(candidate.url):
            return None

        request = Request(
            candidate.url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            },
        )  # noqa: S310
        try:
            with urlopen(request, timeout=12) as response:
                status = getattr(response, "status", 200)
                if status < 200 or status >= 400:
                    return None
                final_url = response.geturl()
                final_host = (urlparse(final_url).hostname or "").casefold()
                if any(hint in final_host for hint in _AGGREGATOR_HOST_HINTS):
                    return None
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    return None
                content_type = response.headers.get("Content-Type", "")
                charset = response.headers.get_content_charset() or "utf-8"
        except Exception:
            return None

        page = raw.decode(charset, errors="ignore")
        job_schema = _extract_job_posting_schema(page) if "html" in content_type or "<html" in page.casefold() else {}
        if not job_schema and not _looks_like_individual_job_url(final_url):
            return None
        page_text = _html_to_job_text(page) if "<" in page else _normalize_whitespace(page)
        searchable = f"{candidate.title}\n{candidate.description}\n{page_text}".casefold()
        if any(marker in searchable for marker in _INACTIVE_JOB_MARKERS):
            return None
        if job_schema and _job_schema_is_expired(job_schema):
            return None

        title = _normalize_whitespace(str(job_schema.get("title") or candidate.title))
        description = _schema_description(job_schema) or page_text or candidate.description
        if not title or not _role_title_matches(role, title, description):
            return None

        verified_location = _schema_location(job_schema) or candidate.location
        if location and not _location_matches(location, verified_location, description):
            return None
        if work_mode and not _work_mode_matches(work_mode, verified_location, description):
            return None
        if job_type and not _job_type_matches(job_type, job_schema, description):
            return None
        if experience and not _experience_filter_matches(experience, f"{title}. {description}"):
            return None
        if salary_range and not _salary_filter_matches(salary_range, candidate.salary):
            return None
        if date_posted and not _date_filter_matches(date_posted, _schema_date_posted(job_schema) or candidate.posted_at):
            return None

        company = _schema_company(job_schema) or candidate.company
        if not company:
            company = _extract_company_name(page_text, final_url, "")
        if not company:
            return None

        candidate.title = title
        candidate.company = company
        candidate.location = verified_location
        candidate.description = _normalize_whitespace(description)[:1200]
        candidate.url = final_url
        candidate.source = _career_source_name(final_url)
        candidate.career_source = candidate.source
        candidate.posted_at = _schema_date_posted(job_schema) or candidate.posted_at
        candidate.source_job_id = _schema_job_id(job_schema, final_url)
        candidate.requisition_id = _normalize_whitespace(str(job_schema.get("identifier", {}).get("value") or "")) if isinstance(job_schema.get("identifier"), dict) else ""
        candidate.company_domain = _schema_company_domain(job_schema, final_url)
        connector = connector_for_url(final_url)
        source = connector.discover_company(final_url, company)
        candidate.ats_provider = connector.provider
        candidate.career_page_url = source.career_url
        candidate.source_confidence = 0.97 if connector.provider != "custom" else 0.85
        requirements = extract_requirements(candidate.description)
        candidate.required_skills = requirements["required_skills"]
        candidate.preferred_skills = requirements["preferred_skills"]
        candidate.responsibilities = requirements["responsibilities"]
        candidate.minimum_experience = requirements["minimum_experience"]
        candidate.maximum_experience = requirements["maximum_experience"]
        candidate.last_verified_at = datetime.now(timezone.utc).isoformat()
        candidate.verification_status = "verified_active"
        candidate.verification_reason = (
            f"Live page and JobPosting structured data verified at {candidate.last_verified_at}"
            if job_schema
            else f"Live direct job page verified at {candidate.last_verified_at}"
        )
        return candidate

    def _apply_evidence_matching(
        self,
        jobs: list[JobPosting],
        parsed_resume: ParsedResumeData,
    ) -> list[JobPosting]:
        for job in jobs:
            normalized = NormalizedJobPosting(
                source_job_id=job.source_job_id,
                requisition_id=job.requisition_id,
                company_name=job.company,
                company_domain=job.company_domain,
                title=job.title,
                normalized_title=_normalize_whitespace(job.title).casefold(),
                location=job.location,
                work_mode=(job.work_mode.casefold().replace("on-site", "onsite") if job.work_mode else "unknown"),
                employment_type="",
                minimum_experience=job.minimum_experience,
                maximum_experience=job.maximum_experience,
                required_skills=job.required_skills,
                preferred_skills=job.preferred_skills,
                responsibilities=job.responsibilities,
                description=job.description,
                apply_url=job.url,
                career_page_url=job.career_page_url,
                source_url=job.url,
                ats_provider=job.ats_provider or "custom",
                last_verified_at=datetime.fromisoformat(job.last_verified_at) if job.last_verified_at else None,
                verification_status="verified_active",
                source_confidence=0.97 if job.ats_provider and job.ats_provider != "custom" else 0.85,
                source_evidence=extract_requirements(job.description)["source_evidence"],
            )
            match = match_resume_to_job(parsed_resume, normalized)
            job.resume_match_score = match.score
            job.required_matched = match.required_matched
            job.required_total = match.required_total
            job.match_breakdown = match.breakdown
            job.match_evidence = [item.model_dump(mode="json") for item in match.evidence]
            score_reasons = [
                (
                    f"{match.required_matched}/{match.required_total} required skills matched"
                    if match.required_total
                    else "Required skills not specified"
                ),
                *[f"{label.replace('_', ' ').title()}: {points} points" for label, points in match.breakdown.items()],
            ]
            job.match_reasons = [*score_reasons, *match.match_reasons]
            job.missing_requirements = match.missing_required
        return sorted(jobs, key=lambda item: item.resume_match_score, reverse=True)

    def _apply_company_preference(self, jobs: list[JobPosting], company_category: str) -> list[JobPosting]:
        category = company_category.strip().casefold()
        if not category:
            return jobs
        preferred = _TIER_1_HINTS if "tier 1" in category else _TIER_2_HINTS if "tier 2" in category else set()
        if not preferred:
            return jobs

        def sort_key(job: JobPosting) -> tuple[int, int, str]:
            name = job.company.casefold()
            preferred_score = 0 if any(hint in name for hint in preferred) else 1
            salary_score = 0 if job.salary else 1
            return (preferred_score, salary_score, name)

        return sorted(jobs, key=sort_key)

    def _rank_jobs_for_resume(
        self,
        jobs: list[JobPosting],
        role: str,
        resume_title: str = "",
        resume_skills: list[str] | None = None,
    ) -> list[JobPosting]:
        resume_skills = [skill.casefold() for skill in (resume_skills or []) if skill.strip()]
        role_lower = role.casefold()
        resume_title_lower = resume_title.casefold()

        def recency_score(posted_at: str) -> int:
            lowered = (posted_at or "").casefold()
            if any(term in lowered for term in ["today", "hour", "just posted", "1 day", "2 days", "3 days"]):
                return 3
            if any(term in lowered for term in ["4 days", "5 days", "6 days", "week"]):
                return 2
            return 1 if lowered else 0

        def fit_score(job: JobPosting) -> tuple[int, int, int, str]:
            haystack = f"{job.title} {job.description} {job.company}".casefold()
            role_points = 3 if role_lower and role_lower in haystack else 0
            title_points = 2 if resume_title_lower and resume_title_lower in haystack else 0
            skill_points = sum(1 for skill in resume_skills if skill in haystack)
            active_points = recency_score(job.posted_at)
            source_points = 1 if job.url and job.url != "#" else 0
            total = role_points + title_points + skill_points + active_points + source_points
            return (total, active_points, skill_points, (job.title or "").casefold())

        ranked = [
            job for job in jobs
            if job.title.strip() and job.company.strip() and job.url.strip()
        ]
        for job in ranked:
            haystack = f"{job.title} {job.description}".casefold()
            required = _dedupe_strings([skill for skill in _KNOWN_SKILLS if skill in haystack])[:12]
            matched = [skill for skill in resume_skills if skill in haystack]
            missing = [skill for skill in required if skill not in matched]
            role_match = bool(role_lower and role_lower in haystack)
            title_match = bool(resume_title_lower and resume_title_lower in haystack)
            skill_coverage = len(matched) / max(len(required), 1) if required else min(len(matched) / max(len(resume_skills), 1), 1)
            score = round((45 if role_match else 20 if any(token in haystack for token in role_lower.split()) else 0) + (35 * skill_coverage) + (10 if title_match else 0) + (10 if recency_score(job.posted_at) >= 2 else 5))
            job.required_skills = required
            job.resume_match_score = min(100, score)
            job.match_reasons = _dedupe_strings([
                "Target role appears in the job title or description" if role_match else "Related role terminology detected",
                f"Matched resume skills: {', '.join(matched[:6])}" if matched else "No explicit resume skill overlap detected",
                "Recently posted" if recency_score(job.posted_at) >= 2 else "Posting date available" if job.posted_at else "",
            ])
            job.missing_requirements = missing[:8]
            job.work_mode = "Remote" if "remote" in haystack else "Hybrid" if "hybrid" in haystack else "On-site" if "on-site" in haystack or "onsite" in haystack else ""
            experience_match = re.search(r"\b(\d+\s*(?:\+|to|-)?\s*\d*\s*years?)\b", haystack)
            job.experience = experience_match.group(1) if experience_match else ""
        ranked.sort(key=fit_score, reverse=True)
        return ranked[:10]

    def _fetch_job_description(self, url: str) -> dict[str, str]:
        if not url.lower().startswith(("http://", "https://")):
            return {
                "text": "",
                "status": "needs_manual_jd",
                "warning": "Only public http/https job URLs are supported. Paste the job description text instead.",
                "role_title": "",
                "company": "",
                "location": "",
            }

        try:
            req = Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                },
            )  # noqa: S310
            with urlopen(req, timeout=20) as response:
                content_type = response.headers.get("Content-Type", "")
                raw_html = response.read().decode("utf-8", errors="ignore")
        except Exception as exc:
            logger.warning("Job URL fetch failed for %s: %s", url, exc)
            return {
                "text": "",
                "status": "needs_manual_jd",
                "warning": "The job page could not be fetched reliably. Paste the job description text instead.",
                "role_title": "",
                "company": "",
                "location": "",
            }

        if "html" not in content_type and "<html" not in raw_html.casefold():
            return {
                "text": "",
                "status": "needs_manual_jd",
                "warning": "The URL did not return a readable public job page. Paste the job description text instead.",
                "role_title": "",
                "company": "",
                "location": "",
            }

        page_title = _extract_html_title(raw_html)
        cleaned_text = _html_to_job_text(raw_html)
        role_title = _extract_role_title(cleaned_text, page_title)
        company = _extract_company_name(cleaned_text, url, "")
        location = _extract_location(cleaned_text, "")
        warning = ""
        status = "url_extracted"
        if len(cleaned_text.split()) < 120 or _looks_like_navigation_dump(cleaned_text):
            status = "needs_manual_jd"
            warning = "The public URL did not expose a full job description. Paste the JD text for reliable matching."

        return {
            "text": cleaned_text,
            "status": status,
            "warning": warning,
            "role_title": role_title,
            "company": company,
            "location": location,
        }

    def _manual_jd_response(
        self,
        target_role: str,
        location: str,
        warning: str,
        company: str = "",
    ) -> JobFitResponse:
        safe_role = target_role or "Target role"
        return JobFitResponse(
            company=company,
            role_title=safe_role,
            role_family=_infer_role_family(safe_role),
            role_summary="Paste the job description text to unlock an evidence-based fit map, gap analysis, and tailoring plan.",
            location=location,
            fit_score=0,
            readiness_score=0,
            risk_score=100,
            decision_label="Maybe",
            top_match_reasons=[],
            top_risks=[warning],
            evidence_map=[],
            highlight_points=[],
            gap_actions=["Paste the job description text so the agent can verify the actual role requirements."],
            tailoring_plan=TailoredSectionPlan(
                summary_rewrite_guidance="Paste the job description text first so the summary can mirror the actual keywords and scope.",
            ),
            recruiter_outreach_draft="",
            screening_answers=[],
            interview_focus_areas=["Paste the job description text to generate focused interview proof points."],
            matched_search_title=safe_role,
            jd_quality_warning=warning,
            source_status="needs_manual_jd",
        )

    def _derive_analysis_from_parsed_resume(self, parsed_resume: ParsedResumeData) -> ResumeAnalysisResponse:
        skills = parsed_resume.skills[:15]
        current_role = parsed_resume.title or (parsed_resume.experience[0].role if parsed_resume.experience else "Technology Professional")
        recommended_roles = [current_role] if current_role else []
        if not recommended_roles and skills:
            recommended_roles = [skills[0]]
        experience_label = f"{len(parsed_resume.experience)} role(s) detected" if parsed_resume.experience else ""
        education_label = ""
        if parsed_resume.education:
            first_education = parsed_resume.education[0]
            education_label = " - ".join(part for part in [first_education.degree, first_education.university] if part)
        return ResumeAnalysisResponse(
            name=parsed_resume.name,
            current_role=current_role,
            experience_years=experience_label,
            skills=skills,
            education=education_label,
            resume_score=68 if parsed_resume.summary and parsed_resume.education else 62,
            strengths=[
                "Structured resume data is available for tailoring.",
                "Profile links were detected." if (parsed_resume.linkedin or parsed_resume.github) else "Resume content is ready for a quick refresh.",
            ],
            gaps=[
                item
                for item in [
                    None if parsed_resume.summary else "Add a stronger 2-3 line professional summary at the top",
                    None if parsed_resume.linkedin or parsed_resume.github else "Add LinkedIn or GitHub so recruiters can verify your profile quickly",
                    None if parsed_resume.education else "Add education details so the resume is complete",
                ]
                if item
            ],
            recommendations=[
                item
                for item in [
                    "Use the AI Job Agent to refresh the resume before applying.",
                    None if parsed_resume.summary else "Write a role-aligned summary using your strongest skills and projects",
                    None if parsed_resume.linkedin or parsed_resume.github else "Include your LinkedIn and GitHub links in the header",
                ]
                if item
            ],
            recommended_roles=recommended_roles,
            summary=parsed_resume.summary or "Structured resume data is ready for role-specific tailoring.",
        )

    def _polish_job_fit_response(
        self,
        response: JobFitResponse,
        parsed_resume: ParsedResumeData,
        resume_analysis: ResumeAnalysisResponse,
        job_text: str,
    ) -> JobFitResponse:
        if self._ai_client is None:
            return response

        try:
            base_payload = {
                "base_result": response.model_dump(mode="json"),
                "resume_analysis": resume_analysis.model_dump(mode="json"),
                "parsed_resume": parsed_resume.model_dump(mode="json"),
                "job_description": job_text[:10000],
            }
            result = self._ai_client.responses.create(  # type: ignore[union-attr]
                model=self._model,
                instructions=_JOB_FIT_POLISH_INSTRUCTIONS,
                input=json.dumps(base_payload, indent=2),
                temperature=0.0,
            )
            raw = (getattr(result, "output_text", "") or "").strip()
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)
            polished = json.loads(raw)
            preserved = response.model_dump(mode="json")
            for field in [
                "role_summary",
                "top_match_reasons",
                "top_risks",
                "highlight_points",
                "gap_actions",
                "recruiter_outreach_draft",
                "screening_answers",
                "interview_focus_areas",
            ]:
                if polished.get(field):
                    preserved[field] = polished[field]
            if polished.get("tailoring_plan"):
                preserved["tailoring_plan"] = {
                    **preserved.get("tailoring_plan", {}),
                    **polished["tailoring_plan"],
                }
            return JobFitResponse(**preserved)
        except Exception as exc:
            logger.warning("Job fit AI polish failed; using deterministic output: %s", exc)
            return response

    def _build_tailored_resume_request(self, payload: TailoredResumeExportRequest) -> ResumeRequest:
        parsed = payload.final_resume or payload.parsed_resume
        analysis = payload.resume_analysis or self._derive_analysis_from_parsed_resume(parsed)
        job_fit = payload.job_fit

        if not parsed.name.strip():
            raise ValueError("Candidate name is required before resume generation. Verify the resume information first.")

        target_role = payload.target_role.strip() or (job_fit.role_title if job_fit else "") or parsed.title or analysis.current_role or (analysis.recommended_roles[0] if analysis.recommended_roles else "Technology Professional")
        company = payload.company.strip() or (job_fit.company if job_fit else "")

        prioritized_skills = _prioritize_skills(parsed, analysis, job_fit)
        ordered_experience = _order_experience(parsed.experience, job_fit)
        ordered_projects = _order_projects(parsed.projects, job_fit)
        cleaned_custom_sections = _filter_custom_sections(parsed.custom_sections)

        content_locked = payload.final_resume is not None
        summary = parsed.summary if content_locked else _compose_tailored_summary(parsed, analysis, job_fit, target_role, company)
        headline = target_role

        experience = [
            ExperienceItem(
                company=item.company,
                role=item.role,
                description=item.description if content_locked else _refine_description(item.description, target_role, company, job_fit),
                location=item.location,
                dates=item.dates,
            )
            for item in ordered_experience
        ]
        projects = [
            ProjectItem(
                name=item.name,
                description=item.description if content_locked else _refine_description(item.description, target_role, company, job_fit, project_name=item.name),
                technologies=item.technologies,
                dates=item.dates,
            )
            for item in ordered_projects
        ]

        return ResumeRequest(
            content_locked=content_locked,
            name=parsed.name,
            email=parsed.email,
            phone=parsed.phone,
            location=parsed.location,
            linkedin=parsed.linkedin,
            github=parsed.github,
            title=headline,
            summary=summary,
            skills=prioritized_skills,
            skill_groups=[],
            experience=experience,
            projects=projects,
            education=parsed.education,
            certifications=parsed.certifications,
            custom_sections=cleaned_custom_sections,
            section_order=_normalize_tailored_section_order(parsed.section_order, cleaned_custom_sections),
        )

    def _fallback_refresh_preview(
        self,
        parsed_resume: ParsedResumeData,
        analysis: ResumeAnalysisResponse,
        target_role: str = "",
    ) -> ResumeRefreshPreviewResponse:
        lead_role = (
            target_role.strip()
            or parsed_resume.title
            or analysis.current_role
            or (analysis.recommended_roles[0] if analysis.recommended_roles else "")
            or "Technology Professional"
        )
        skills = _dedupe_strings([*parsed_resume.skills, *analysis.skills])[:8]
        focus_experiences = [
            item for item in [
                *[f"{entry.role} at {entry.company}" for entry in parsed_resume.experience if entry.role or entry.company],
                *[project.name for project in parsed_resume.projects if project.name],
            ]
            if item
        ][:3]
        missing_prompts = _build_missing_prompts(parsed_resume)
        improvements: list[str] = []
        return ResumeRefreshPreviewResponse(
            lead_role=lead_role,
            summary_guide=parsed_resume.summary,
            key_skills=skills,
            improvements=improvements,
            focus_experiences=focus_experiences,
            missing_prompts=missing_prompts,
            generated_with_ai=False,
        )


def _build_portal_cards(role: str, location: str, source_urls: dict[str, str]) -> list[JobPosting]:
    location_label = location or "India"
    cards = []
    portal_map = {
        "LinkedIn": ("linkedin.com", "linkedin"),
        "Naukri": ("naukri.com", "naukri"),
        "Indeed": ("indeed.com", "indeed"),
        "Google Jobs": ("google.com", "google"),
        "Internshala": ("internshala.com", "internshala"),
    }
    for portal_name, (domain, source) in portal_map.items():
        cards.append(
            JobPosting(
                title=f"{role} — Search on {portal_name}",
                company=portal_name,
                location=location_label,
                description=f"Click to view all {role} openings in {location_label} on {portal_name}. Updated daily.",
                url=source_urls.get(portal_name, f"https://{domain}"),
                source=source,
                posted_at="Live",
                salary="",
                posting_type="external_search",
            )
        )
    return cards


def _select_best_job_link(item: dict, preferred_portals: list[str] | None = None) -> tuple[str, str]:
    choices: list[tuple[str, str]] = []
    for option in item.get("apply_options", []) or []:
        link = str(option.get("link") or "").strip()
        if link:
            choices.append((link, str(option.get("title") or "")))
    for option in item.get("related_links", []) or []:
        link = str(option.get("link") or "").strip()
        if link:
            choices.append((link, str(option.get("text") or option.get("title") or "")))
    share_link = str(item.get("share_link") or "").strip()
    if share_link:
        choices.append((share_link, "Google Jobs"))

    requested = {value.casefold() for value in (preferred_portals or []) if value.strip()}

    def score(choice: tuple[str, str]) -> tuple[int, int]:
        link, label = choice
        host = (urlparse(link).hostname or "").casefold()
        direct_ats = any(hint in host for hint in _DIRECT_ATS_HOST_HINTS)
        aggregator = any(hint in host for hint in _AGGREGATOR_HOST_HINTS)
        preferred = any(value in f"{host} {label.casefold()}" for value in requested)
        company_or_careers = any(token in f"{host} {link.casefold()}" for token in ["career", "jobs.", "job-"])
        return (
            (80 if direct_ats else 0)
            + (35 if company_or_careers else 0)
            + (20 if preferred else 0)
            - (60 if aggregator else 0),
            -len(link),
        )

    for link, label in sorted(choices, key=score, reverse=True):
        if _is_safe_public_job_url(link):
            return link, label or _career_source_name(link)
    return "", ""


def _career_source_name(url: str) -> str:
    host = (urlparse(url).hostname or "").casefold().removeprefix("www.")
    known = {
        "greenhouse.io": "Greenhouse",
        "lever.co": "Lever",
        "myworkdayjobs.com": "Workday",
        "smartrecruiters.com": "SmartRecruiters",
        "ashbyhq.com": "Ashby",
        "icims.com": "iCIMS",
        "jobvite.com": "Jobvite",
        "workable.com": "Workable",
        "linkedin.com": "LinkedIn",
        "indeed.": "Indeed",
        "naukri.com": "Naukri",
    }
    for hint, label in known.items():
        if hint in host:
            return label
    if not host:
        return "Company careers"
    parts = host.split(".")
    company_part = parts[-2] if len(parts) >= 2 else parts[0]
    return f"{company_part.replace('-', ' ').title()} careers"


def _is_safe_public_job_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return False
        host = parsed.hostname.casefold()
        if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
            return False
        try:
            address = ipaddress.ip_address(host)
            return not (
                address.is_private
                or address.is_loopback
                or address.is_link_local
                or address.is_reserved
                or address.is_multicast
            )
        except ValueError:
            return True
    except ValueError:
        return False


def _resolves_to_public_address(url: str) -> bool:
    host = urlparse(url).hostname
    if not host:
        return False
    try:
        addresses = {
            item[4][0]
            for item in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            if item[4]
        }
        if not addresses:
            return False
        return all(
            not (
                (address := ipaddress.ip_address(value)).is_private
                or address.is_loopback
                or address.is_link_local
                or address.is_reserved
                or address.is_multicast
            )
            for value in addresses
        )
    except (OSError, ValueError):
        return False


def _extract_job_posting_schema(page: str) -> dict:
    scripts = re.findall(
        r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
        page,
        re.IGNORECASE | re.DOTALL,
    )
    for raw in scripts:
        clean = unescape(raw).strip()
        try:
            payload = json.loads(clean)
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        posting = _find_job_posting_object(payload)
        if posting:
            return posting
    return {}


def _find_job_posting_object(value: object) -> dict:
    if isinstance(value, dict):
        schema_type = value.get("@type")
        types = schema_type if isinstance(schema_type, list) else [schema_type]
        if any(str(item).casefold() == "jobposting" for item in types):
            return value
        for child in value.values():
            match = _find_job_posting_object(child)
            if match:
                return match
    elif isinstance(value, list):
        for child in value:
            match = _find_job_posting_object(child)
            if match:
                return match
    return {}


def _job_schema_is_expired(schema: dict) -> bool:
    raw = str(schema.get("validThrough") or "").strip()
    if not raw:
        return False
    try:
        normalized = raw.replace("Z", "+00:00")
        expires_at = datetime.fromisoformat(normalized)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return expires_at < datetime.now(timezone.utc)
    except ValueError:
        return False


def _schema_description(schema: dict) -> str:
    raw = str(schema.get("description") or "")
    if not raw:
        return ""
    return _normalize_whitespace(unescape(re.sub(r"<[^>]+>", " ", raw)))


def _schema_company(schema: dict) -> str:
    organization = schema.get("hiringOrganization") or {}
    if isinstance(organization, dict):
        return _normalize_whitespace(str(organization.get("name") or ""))
    return ""


def _schema_location(schema: dict) -> str:
    locations = schema.get("jobLocation") or []
    if isinstance(locations, dict):
        locations = [locations]
    values: list[str] = []
    for location in locations if isinstance(locations, list) else []:
        if not isinstance(location, dict):
            continue
        address = location.get("address") or {}
        if not isinstance(address, dict):
            continue
        values.extend(
            str(address.get(key) or "").strip()
            for key in ["addressLocality", "addressRegion", "addressCountry"]
            if str(address.get(key) or "").strip()
        )
    applicant_location = schema.get("applicantLocationRequirements") or []
    if not values and isinstance(applicant_location, dict):
        values.append(str(applicant_location.get("name") or "").strip())
    if not values and str(schema.get("jobLocationType") or "").casefold() == "telecommute":
        values.append("Remote")
    return ", ".join(_dedupe_strings(values))


def _schema_date_posted(schema: dict) -> str:
    return _normalize_whitespace(str(schema.get("datePosted") or ""))


def _schema_job_id(schema: dict, url: str) -> str:
    identifier = schema.get("identifier")
    if isinstance(identifier, dict) and identifier.get("value"):
        return _normalize_whitespace(str(identifier["value"]))
    path_parts = [part for part in urlparse(url).path.split("/") if part]
    return path_parts[-1][:180] if path_parts else ""


def _looks_like_individual_job_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold()
    parts = [part for part in parsed.path.split("/") if part]
    if any(hint in host for hint in _DIRECT_ATS_HOST_HINTS):
        return len(parts) >= 2 and any(
            token in parsed.path.casefold()
            for token in ["/job", "/jobs", "/posting", "/requisition", "/position"]
        ) or ("lever.co" in host and len(parts) >= 2)
    return len(parts) >= 2 and any(
        token in parsed.path.casefold()
        for token in ["/job/", "/jobs/", "/career/", "/careers/", "/position/", "/opening/"]
    )


def _schema_company_domain(schema: dict, url: str) -> str:
    organization = schema.get("hiringOrganization") or {}
    same_as = str(organization.get("sameAs") or "") if isinstance(organization, dict) else ""
    host = (urlparse(same_as).hostname or "").casefold().removeprefix("www.")
    if host:
        return host
    source_host = (urlparse(url).hostname or "").casefold().removeprefix("www.")
    return "" if any(hint in source_host for hint in _DIRECT_ATS_HOST_HINTS) else source_host


def _role_title_matches(requested_role: str, job_title: str, description: str = "") -> bool:
    requested = _normalize_role_text(requested_role)
    title = _normalize_role_text(job_title)
    if not requested or not title:
        return False
    if requested in title or title in requested:
        return True

    occupations = {
        "engineer": {"engineer", "developer", "architect"},
        "developer": {"engineer", "developer"},
        "scientist": {"scientist"},
        "analyst": {"analyst"},
        "manager": {"manager", "lead", "head"},
        "designer": {"designer"},
        "consultant": {"consultant"},
        "intern": {"intern", "trainee", "apprentice"},
    }
    requested_tokens = set(requested.split())
    title_tokens = set(title.split())
    requested_occupation = next((key for key in occupations if key in requested_tokens), "")
    if requested_occupation and not (occupations[requested_occupation] & title_tokens):
        return False
    if "intern" in title_tokens and "intern" not in requested_tokens:
        return False

    ignored = {"senior", "junior", "lead", "staff", "principal", "associate", "the"}
    meaningful = requested_tokens - ignored
    overlap = meaningful & title_tokens
    if meaningful and len(overlap) / len(meaningful) >= 0.5:
        return True

    specialties = meaningful - set().union(*occupations.values())
    description_tokens = set(_normalize_role_text(description[:1500]).split())
    return bool(requested_occupation and specialties and len(specialties & description_tokens) / len(specialties) >= 0.6)


def _normalize_role_text(value: str) -> str:
    lowered = _normalize_whitespace(value).casefold()
    replacements = {
        "gen ai": "generative ai",
        "genai": "generative ai",
        "artificial intelligence": "ai",
        "machine learning": "ml",
        "software development": "developer",
    }
    for source, replacement in replacements.items():
        lowered = lowered.replace(source, replacement)
    return " ".join(re.findall(r"[a-z0-9+#.]+", lowered))


def _location_matches(requested: str, actual: str, description: str) -> bool:
    requested_text = _normalize_role_text(requested).replace("bangalore", "bengaluru")
    actual_text = _normalize_role_text(actual).replace("bangalore", "bengaluru")
    page_text = _normalize_role_text(description[:1200]).replace("bangalore", "bengaluru")
    if "remote" in actual_text or "remote" in page_text:
        return True
    requested_parts = {
        token for token in requested_text.split()
        if token not in {"india", "state", "city"} and len(token) > 2
    }
    if not requested_parts:
        return True
    return bool(requested_parts & set(actual_text.split()))


def _work_mode_matches(requested: str, actual_location: str, description: str) -> bool:
    mode = requested.casefold().replace("onsite", "on-site")
    haystack = f"{actual_location} {description[:1600]}".casefold().replace("onsite", "on-site")
    if mode == "remote":
        return "remote" in haystack or "telecommute" in haystack
    if mode == "hybrid":
        return "hybrid" in haystack
    if mode == "on-site":
        return "remote" not in haystack and "hybrid" not in haystack
    return True


def _job_type_matches(requested: str, schema: dict, description: str) -> bool:
    target = requested.casefold().replace("full time", "full-time").replace("part time", "part-time")
    employment = schema.get("employmentType") or []
    if isinstance(employment, str):
        employment = [employment]
    haystack = " ".join(str(value) for value in employment).casefold().replace("_", "-")
    haystack = f"{haystack} {description[:1200].casefold()}"
    aliases = {
        "full-time": ("full-time", "full time", "fulltime"),
        "part-time": ("part-time", "part time", "parttime"),
        "contract": ("contract", "contractor", "temporary"),
        "internship": ("internship", "intern"),
    }
    return any(alias in haystack for alias in aliases.get(target, (target,)))


def _experience_filter_matches(requested: str, description: str) -> bool:
    user_values = [float(value) for value in re.findall(r"\d+(?:\.\d+)?", requested)]
    if not user_values:
        return True
    user_max = max(user_values)
    fragments = [line.strip() for line in re.split(r"[\n.!?]+", description) if line.strip()]
    required_lines = []
    for index, line in enumerate(fragments):
        lowered = line.casefold()
        if "preferred" in lowered:
            continue
        if index == 0 or any(
            term in lowered
            for term in [
                "required", "minimum", "must have", "at least", "experience",
                "years in", "years of", "you have", "looking for", "qualifications",
            ]
        ):
            required_lines.append(line)

    required_years: list[float] = []
    range_pattern = re.compile(
        r"(?<!\d)(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\b",
        re.IGNORECASE,
    )
    single_pattern = re.compile(
        r"(?<!\d)(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b",
        re.IGNORECASE,
    )
    for line in required_lines:
        range_spans: list[tuple[int, int]] = []
        for match in range_pattern.finditer(line):
            required_years.append(float(match.group(1)))
            range_spans.append(match.span())
        for match in single_pattern.finditer(line):
            if any(start <= match.start() < end for start, end in range_spans):
                continue
            required_years.append(float(match.group(1)))
    if required_years:
        return min(required_years) <= user_max

    title = fragments[0].casefold() if fragments else ""
    inferred_minimum = 0.0
    if re.search(r"\b(principal|director|head)\b", title):
        inferred_minimum = 7.0
    elif re.search(r"\b(staff|architect|manager)\b", title):
        inferred_minimum = 5.0
    elif re.search(r"\b(senior|sr\.?|lead)\b", title):
        inferred_minimum = 3.0
    elif re.search(r"\b(?:engineer|developer)\s+(?:iii|3)\b", title):
        inferred_minimum = 4.0
    elif re.search(r"\b(?:engineer|developer)\s+(?:ii|2)\b", title):
        inferred_minimum = 2.0
    return inferred_minimum <= user_max


def _salary_filter_matches(requested: str, actual: str) -> bool:
    requested_values = _salary_values_lpa(requested)
    actual_values = _salary_values_lpa(actual)
    if not requested_values or not actual_values:
        return True
    requested_min = min(requested_values)
    actual_max = max(actual_values)
    return actual_max >= requested_min


def _salary_values_lpa(value: str) -> list[float]:
    clean = (value or "").casefold().replace(",", "")
    values = [float(item) for item in re.findall(r"\d+(?:\.\d+)?", clean)]
    if not values:
        return []
    if any(unit in clean for unit in ["lpa", "lakh", "lac"]):
        return values
    if any(unit in clean for unit in ["month", "monthly", "/mo"]):
        return [item * 12 / 100_000 if item >= 1_000 else item * 12 for item in values]
    return [item / 100_000 if item >= 10_000 else item for item in values]


def _date_filter_matches(requested: str, posted_at: str) -> bool:
    if not requested or not posted_at:
        return True
    preference = requested.casefold()
    posted = posted_at.casefold()
    if preference == "today":
        return any(term in posted for term in ["today", "hour", "just posted", "0 day"])
    if "3 day" in preference:
        match = re.search(r"(\d+)\s*day", posted)
        return any(term in posted for term in ["today", "hour", "just posted"]) or bool(match and int(match.group(1)) <= 3)
    if "week" in preference:
        return _posted_recency_score(posted_at) >= 2
    try:
        parsed = datetime.fromisoformat(posted_at.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        maximum_days = 31 if "month" in preference else 7
        return (datetime.now(timezone.utc) - parsed).days <= maximum_days
    except ValueError:
        return True


def _canonical_job_key(job: JobPosting) -> str:
    parsed = urlparse(job.url)
    clean_path = parsed.path.rstrip("/").casefold()
    return f"{job.company.casefold()}::{job.title.casefold()}::{parsed.hostname or ''}{clean_path}"


def _diversify_jobs_by_company(jobs: list[JobPosting], limit: int) -> list[JobPosting]:
    """Preserve ranking while preferring one result per company."""
    unique: list[JobPosting] = []
    overflow: list[JobPosting] = []
    companies: set[str] = set()
    for job in jobs:
        company = _normalize_whitespace(job.company).casefold()
        if company and company not in companies:
            companies.add(company)
            unique.append(job)
        else:
            overflow.append(job)
    return [*unique, *overflow][:limit]


def _posted_recency_score(posted_at: str) -> int:
    lowered = (posted_at or "").casefold()
    if any(term in lowered for term in ["today", "hour", "just posted", "1 day", "2 days", "3 days"]):
        return 3
    if any(term in lowered for term in ["4 days", "5 days", "6 days", "week"]):
        return 2
    try:
        posted = datetime.fromisoformat(lowered.replace("z", "+00:00"))
        if posted.tzinfo is None:
            posted = posted.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - posted).days
        return 3 if age_days <= 3 else 2 if age_days <= 7 else 1
    except ValueError:
        return 1 if lowered else 0


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _excel_hyperlink(url: str, label: str = "Apply Here") -> str:
    clean_url = _normalize_whitespace(url)
    clean_label = _normalize_whitespace(label) or "Apply Here"
    if not clean_url:
        return ""
    safe_url = clean_url.replace('"', '""')
    safe_label = clean_label.replace('"', '""')
    return f'=HYPERLINK("{safe_url}","{safe_label}")'


def _normalize_salary_display(value: str) -> str:
    clean = _normalize_whitespace(value)
    if not clean:
        return ""
    lowered = clean.casefold()
    if any(token in lowered for token in ["lpa", "lak", "month", "monthly", "/month", "per month", "annum", "pa", "ctc"]):
        return clean
    if re.fullmatch(r"\d+(?:\.\d+)?", clean):
        numeric = float(clean)
        if numeric >= 100_000:
            return f"{numeric / 100_000:g} LPA"
        return f"{numeric:g} LPA"
    return clean


def _experience_label(minimum: float | None, maximum: float | None) -> str:
    if minimum is not None and maximum is not None:
        return f"{minimum:g}-{maximum:g} years"
    if minimum is not None:
        return f"{minimum:g}+ years"
    if maximum is not None:
        return f"Up to {maximum:g} years"
    return ""


def _extract_html_title(html: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if not match:
        return ""
    return _normalize_whitespace(unescape(re.sub(r"<[^>]+>", " ", match.group(1))))


def _html_to_job_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style|svg|noscript|iframe)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?is)<(nav|header|footer|aside|form)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|section|article|h1|h2|h3|h4|h5|h6)>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    lines = []
    for raw_line in text.splitlines():
        line = _normalize_whitespace(raw_line)
        if not line or len(line) < 20 or len(line) > 320:
            continue
        if _is_noise_line(line):
            continue
        lines.append(line)
    deduped = []
    seen = set()
    for line in lines:
        key = line.casefold()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(line)
    return "\n".join(deduped[:220])


def _looks_like_navigation_dump(text: str) -> bool:
    sample = " ".join(text.splitlines()[:30]).casefold()
    noisy_hits = sum(1 for term in _NAVIGATION_NOISE if term in sample)
    keyword_hits = sum(1 for term in ["responsibilities", "requirements", "qualifications", "experience", "skills", "about the role"] if term in sample)
    return noisy_hits >= 5 and keyword_hits <= 1


def _is_noise_line(line: str) -> bool:
    lowered = line.casefold().strip()
    if lowered in _NAVIGATION_NOISE:
        return True
    if any(lowered == token for token in ["about", "jobs", "careers", "apply now"]):
        return True
    if re.fullmatch(r"[\w\-_/|]+", lowered) and "/" in lowered:
        return True
    words = lowered.split()
    if len(words) <= 3 and any(word in _NAVIGATION_NOISE for word in words):
        return True
    if sum(1 for ch in lowered if ch.isalpha()) < 8:
        return True
    return False


def _extract_role_title(job_text: str, fallback: str = "") -> str:
    lines = [line.strip() for line in job_text.splitlines() if line.strip()]
    for line in lines[:12]:
        lowered = line.casefold()
        if any(word in lowered for word in _ROLE_TITLE_WORDS) and len(line.split()) <= 10 and len(line) <= 140:
            return line
    title_match = re.search(r"(?:role|position|job title)[:\-]\s*([^\n]{5,100})", job_text, re.IGNORECASE)
    if title_match:
        return _normalize_whitespace(title_match.group(1))
    if fallback:
        parts = re.split(r"[|\-–—]", fallback)
        for part in parts:
            clean = _normalize_whitespace(part)
            if any(word in clean.casefold() for word in _ROLE_TITLE_WORDS):
                return clean
    return fallback or "Target Role"


def _extract_company_name(job_text: str, url: str, fallback: str) -> str:
    if fallback:
        return fallback
    match = re.search(r"(?:company|about us|about the company)[:\-]\s*([^\n]{2,120})", job_text, re.IGNORECASE)
    if match:
        candidate = _normalize_whitespace(match.group(1))
        if candidate and not _is_noise_line(candidate):
            return candidate
    parsed = urlparse(url) if url else None
    if parsed and parsed.netloc:
        host = parsed.netloc.casefold().replace("www.", "")
        host = host.split(".")[0].replace("-", " ").replace("_", " ")
        return host.title()
    return ""


def _extract_location(job_text: str, fallback: str) -> str:
    patterns = [
        r"location[:\-]\s*([^\n]{2,100})",
        r"based in\s+([^\n]{2,100})",
        r"work location[:\-]\s*([^\n]{2,100})",
    ]
    for pattern in patterns:
        match = re.search(pattern, job_text, re.IGNORECASE)
        if match:
            location = _normalize_whitespace(match.group(1))
            if location and len(location) <= 100:
                return location
    return fallback


def _build_role_summary(job_text: str, role_title: str, company: str) -> str:
    sentences = [line.strip() for line in job_text.splitlines() if len(line.strip()) > 40]
    for sentence in sentences[:10]:
        lowered = sentence.casefold()
        if any(keyword in lowered for keyword in ["about the role", "you will", "we are looking", "responsible for", "join our team"]):
            return sentence[:280]
    if sentences:
        return sentences[0][:280]
    return f"{role_title} opportunity{f' at {company}' if company else ''}."


def _extract_requirements(job_text: str, role_title: str, target_role: str) -> list[str]:
    lines = [_normalize_whitespace(line) for line in job_text.splitlines() if _normalize_whitespace(line)]
    requirements: list[str] = []
    section_mode = False
    for line in lines:
        lowered = line.casefold()
        if any(header in lowered for header in ["requirements", "qualifications", "what you'll need", "what you bring", "must have", "preferred qualifications", "responsibilities", "what you'll do"]):
            section_mode = True
            continue
        if section_mode and len(line.split()) <= 2:
            section_mode = False
            continue
        if _is_noise_line(line):
            continue
        if section_mode and 6 <= len(line) <= 220:
            requirement = _clean_requirement_line(line)
            if requirement:
                requirements.append(requirement)
                continue
        if any(pattern in lowered for pattern in ["experience with", "experience in", "proficient in", "strong knowledge", "familiar with", "ability to", "years of experience", "bachelor", "master", "degree", "build", "design", "develop", "analyze", "stakeholder"]):
            requirement = _clean_requirement_line(line)
            if requirement:
                requirements.append(requirement)
    if len(requirements) < 4:
        skill_hits = [skill for skill in _KNOWN_SKILLS if skill in job_text.casefold()]
        for skill in skill_hits[:6]:
            requirements.append(f"Experience with {skill.title() if skill.islower() else skill}")
    if len(requirements) < 4 and (role_title or target_role):
        requirements.append(f"Experience aligned with {role_title or target_role}")
    deduped: list[str] = []
    seen = set()
    for item in requirements:
        clean = _normalize_whitespace(item.strip("•- "))
        if not clean or _is_noise_line(clean):
            continue
        key = clean.casefold()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(clean)
    return deduped[:8]


def _clean_requirement_line(line: str) -> str:
    clean = re.sub(r"^[•\-*\d.\)\s]+", "", line)
    clean = _normalize_whitespace(clean)
    if not clean:
        return ""
    if any(noise == clean.casefold() for noise in _NAVIGATION_NOISE):
        return ""
    if len(clean.split()) < 3:
        return ""
    return clean[:220]


def _estimate_candidate_years(experience_years: str, parsed_resume: ParsedResumeData) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)", experience_years or "")
    if match:
        return float(match.group(1))
    dated_years: list[int] = []
    for item in parsed_resume.experience:
        numbers = [int(value) for value in re.findall(r"(20\d{2}|19\d{2})", item.dates)]
        dated_years.extend(numbers)
    if len(dated_years) >= 2:
        return max(dated_years) - min(dated_years) or 1.0
    if parsed_resume.experience:
        return max(1.0, len(parsed_resume.experience) * 1.5)
    return 0.0


def _build_resume_corpus(parsed_resume: ParsedResumeData, analysis: ResumeAnalysisResponse) -> list[str]:
    corpus = [
        parsed_resume.title,
        parsed_resume.summary,
        analysis.summary,
        analysis.current_role,
        *parsed_resume.skills,
        *analysis.skills,
    ]
    for item in parsed_resume.experience:
        corpus.extend([item.role, item.company, item.description, item.location])
    for project in parsed_resume.projects:
        corpus.extend([project.name, project.description, " ".join(project.technologies)])
    for edu in parsed_resume.education:
        corpus.extend([edu.degree, edu.university])
    for cert in parsed_resume.certifications:
        corpus.extend([cert.name, cert.issuer])
    return [_normalize_whitespace(text) for text in corpus if _normalize_whitespace(text)]


def _score_requirement(
    requirement: str,
    parsed_resume: ParsedResumeData,
    resume_corpus: list[str],
    candidate_years: float,
) -> JobRequirementEvidence:
    requirement_lower = requirement.casefold()
    mentioned_skills = [skill for skill in _KNOWN_SKILLS if skill in requirement_lower]
    requirement_tokens = _extract_requirement_tokens(requirement_lower)
    direct_matches = _collect_direct_matches(requirement_lower, mentioned_skills, requirement_tokens, parsed_resume, resume_corpus)
    years_required = _extract_required_years(requirement_lower)
    role_overlap = _text_overlap_score(requirement_lower, " ".join(resume_corpus).casefold())
    evidence_text = "; ".join(direct_matches[:2])

    if years_required is not None and candidate_years + 0.1 >= years_required and (direct_matches or role_overlap >= 0.24):
        return JobRequirementEvidence(
            requirement=requirement,
            evidence=evidence_text or f"Estimated {candidate_years:.1f} years from resume experience history.",
            status="matched",
            confidence="high" if direct_matches else "medium",
            rationale=f"The resume suggests about {candidate_years:.1f} years of relevant experience, which meets the stated requirement.",
        )

    if direct_matches:
        confidence = "high" if len(direct_matches) >= 2 else "medium"
        status = "matched"
        rationale = "The resume contains direct evidence for this requirement."
        if years_required is not None and candidate_years < years_required:
            status = "adjacent"
            confidence = "medium"
            rationale = f"Direct skill evidence exists, but the resume shows about {candidate_years:.1f} years vs a stated {years_required:.1f}+ years. This is adjacent rather than exact."
        return JobRequirementEvidence(
            requirement=requirement,
            evidence=evidence_text,
            status=status,
            confidence=confidence,
            rationale=rationale,
        )

    adjacent = _collect_adjacent_matches(requirement_lower, mentioned_skills, requirement_tokens, parsed_resume, resume_corpus)
    if adjacent or (role_overlap >= 0.36 and _is_requirement_general(requirement_lower)):
        evidence = "; ".join(adjacent[:2]) or _best_overlap_snippet(requirement_lower, resume_corpus)
        rationale = "Related project, tooling, or responsibility evidence is present, even though the exact requirement wording is not explicit."
        if years_required is not None and candidate_years > 0:
            rationale = f"The exact years are not fully proven, but the resume shows related work and roughly {candidate_years:.1f} years of relevant exposure."
        return JobRequirementEvidence(
            requirement=requirement,
            evidence=evidence,
            status="adjacent",
            confidence="medium" if evidence else "low",
            rationale=rationale,
        )

    if years_required is not None and candidate_years > 0 and role_overlap >= 0.18:
        return JobRequirementEvidence(
            requirement=requirement,
            evidence=_best_overlap_snippet(requirement_lower, resume_corpus),
            status="adjacent",
            confidence="low",
            rationale=f"The resume shows some relevant context and about {candidate_years:.1f} years of experience, but not enough direct proof for this requirement.",
        )

    return JobRequirementEvidence(
        requirement=requirement,
        evidence="Direct proof is not visible in the current resume analysis.",
        status="missing",
        confidence="low",
        rationale="No credible direct or adjacent evidence was found in the current resume.",
    )


def _collect_direct_matches(
    requirement_lower: str,
    skills: list[str],
    requirement_tokens: list[str],
    parsed_resume: ParsedResumeData,
    resume_corpus: list[str],
) -> list[str]:
    matches: list[str] = []

    if _is_education_requirement(requirement_lower):
        for edu in parsed_resume.education:
            edu_text = _normalize_whitespace(" | ".join(part for part in [edu.degree, edu.university, edu.dates, edu.location] if part))
            if not edu_text:
                continue
            lowered = edu_text.casefold()
            if any(token in lowered for token in requirement_tokens) or any(term in lowered for term in ["bachelor", "master", "computer science", "engineering"]):
                matches.append(edu_text[:220])
        return matches[:2]

    if skills:
        for skill in skills:
            for text in resume_corpus:
                lowered = text.casefold()
                if skill in lowered and text not in matches:
                    if _requirement_tokens_supported(lowered, requirement_tokens):
                        matches.append(text[:220])
                        break

    if not matches and requirement_tokens:
        for text in resume_corpus:
            lowered = text.casefold()
            token_hits = sum(1 for token in requirement_tokens if token in lowered)
            if token_hits >= 2 and text not in matches:
                matches.append(text[:220])

    return matches[:3]


def _collect_adjacent_matches(
    requirement_lower: str,
    skills: list[str],
    requirement_tokens: list[str],
    parsed_resume: ParsedResumeData,
    resume_corpus: list[str],
) -> list[str]:
    results: list[str] = []

    if _is_education_requirement(requirement_lower):
        return []

    for skill in skills:
        for adjacent in _ADJACENT_SKILL_GROUPS.get(skill, set()):
            for text in resume_corpus:
                lowered = text.casefold()
                if adjacent in lowered and text not in results:
                    if requirement_tokens and not _requirement_tokens_supported(lowered, requirement_tokens, minimum_hits=1):
                        continue
                    results.append(text[:220])
                    break

    if not results and requirement_tokens:
        for text in resume_corpus:
            lowered = text.casefold()
            if _requirement_tokens_supported(lowered, requirement_tokens, minimum_hits=1) and text not in results:
                results.append(text[:220])
                if len(results) >= 3:
                    break
    return results[:3]


def _extract_required_years(text: str) -> float | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:to|-)?\s*(\d+(?:\.\d+)?)?\s+years", text)
    if not match:
        return None
    primary = float(match.group(1))
    secondary = float(match.group(2)) if match.group(2) else primary
    return min(primary, secondary)


def _extract_requirement_tokens(text: str) -> list[str]:
    stop_words = {
        "with", "and", "the", "for", "into", "from", "that", "this", "have", "your", "will", "you",
        "are", "our", "but", "not", "all", "any", "one", "two", "three", "role", "position", "required",
        "preferred", "experience", "years", "comfortable", "understanding", "knowledge", "ability", "design",
        "develop", "build", "deploy", "monitoring", "evaluating", "models", "model", "performance",
    }
    tokens = []
    for token in re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]+", text):
        clean = token.casefold()
        if len(clean) < 3 or clean in stop_words:
            continue
        tokens.append(clean)
    return _dedupe(tokens)[:8]


def _is_education_requirement(text: str) -> bool:
    return any(term in text for term in ["bachelor", "master", "degree", "computer science", "engineering", "university", "college", "bs in"])


def _is_requirement_general(text: str) -> bool:
    return not _is_education_requirement(text) and not any(skill in text for skill in _KNOWN_SKILLS)


def _requirement_tokens_supported(text: str, tokens: list[str], minimum_hits: int = 2) -> bool:
    if not tokens:
        return False
    hits = sum(1 for token in tokens if token in text)
    return hits >= minimum_hits


def _text_overlap_score(source: str, target: str) -> float:
    source_tokens = {token for token in re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]+", source) if len(token) > 2 and token not in _NAVIGATION_NOISE}
    if not source_tokens:
        return 0.0
    target_tokens = set(re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]+", target))
    overlap = len(source_tokens & target_tokens)
    return overlap / max(len(source_tokens), 1)


def _best_overlap_snippet(requirement_lower: str, resume_corpus: Iterable[str]) -> str:
    best_text = ""
    best_score = 0.0
    for text in resume_corpus:
        score = _text_overlap_score(requirement_lower, text.casefold())
        if score > best_score:
            best_score = score
            best_text = text
    return best_text[:220]


def _compute_fit_score(evidence_map: list[JobRequirementEvidence]) -> int:
    if not evidence_map:
        return 0
    weights = {
        ("matched", "high"): 1.0,
        ("matched", "medium"): 0.85,
        ("matched", "low"): 0.72,
        ("adjacent", "high"): 0.68,
        ("adjacent", "medium"): 0.56,
        ("adjacent", "low"): 0.45,
        ("missing", "high"): 0.18,
        ("missing", "medium"): 0.1,
        ("missing", "low"): 0.0,
    }
    score = sum(weights[(item.status, item.confidence)] for item in evidence_map) / len(evidence_map)
    return max(0, min(100, round(score * 100)))


def _compute_readiness_score(
    parsed_resume: ParsedResumeData,
    analysis: ResumeAnalysisResponse,
    evidence_map: list[JobRequirementEvidence],
) -> int:
    fit = _compute_fit_score(evidence_map)
    base = fit * 0.5 + analysis.resume_score * 0.35
    links_bonus = 8 if parsed_resume.linkedin or parsed_resume.github else 0
    summary_bonus = 6 if parsed_resume.summary else 0
    quantified_bonus = 8 if _has_quantified_impact(parsed_resume) else 0
    missing_penalty = sum(4 for item in evidence_map if item.status == "missing")
    readiness = round(base + links_bonus + summary_bonus + quantified_bonus - missing_penalty)
    return max(0, min(100, readiness))


def _compute_risk_score(
    fit_score: int,
    readiness_score: int,
    evidence_map: list[JobRequirementEvidence],
    source_status: str,
) -> int:
    hard_missing = sum(1 for item in evidence_map if item.status == "missing" and _looks_hard_blocker(item.requirement))
    source_penalty = 25 if source_status == "needs_manual_jd" else 0
    risk = round(100 - (fit_score * 0.55 + readiness_score * 0.35) + hard_missing * 12 + source_penalty)
    return max(0, min(100, risk))


def _decision_label(fit_score: int, readiness_score: int, risk_score: int) -> str:
    if fit_score >= 72 and readiness_score >= 62 and risk_score <= 48:
        return "Apply"
    if fit_score >= 42 and risk_score <= 82:
        return "Maybe"
    return "Skip"


def _looks_hard_blocker(requirement: str) -> bool:
    lowered = requirement.casefold()
    return any(term in lowered for term in ["years", "degree", "work authorization", "visa", "onsite", "relocation"])


def _has_quantified_impact(parsed_resume: ParsedResumeData) -> bool:
    texts = [item.description for item in parsed_resume.experience] + [item.description for item in parsed_resume.projects]
    return any(re.search(r"\d", text or "") for text in texts)


def _top_match_reasons(evidence_map: list[JobRequirementEvidence]) -> list[str]:
    results = []
    for item in evidence_map:
        if item.status in {"matched", "adjacent"}:
            results.append(f"{item.requirement}: {item.evidence or item.rationale}")
    return results[:4]


def _top_risks(evidence_map: list[JobRequirementEvidence], jd_quality_warning: str) -> list[str]:
    risks = []
    if jd_quality_warning:
        risks.append(jd_quality_warning)
    for item in evidence_map:
        if item.status == "missing":
            risks.append(f"Missing direct proof for: {item.requirement}")
    return risks[:4]


def _highlight_points(
    evidence_map: list[JobRequirementEvidence],
    parsed_resume: ParsedResumeData,
    analysis: ResumeAnalysisResponse,
) -> list[str]:
    highlights = []
    for item in evidence_map:
        if item.status == "matched":
            highlights.append(f"Lead with {item.requirement} because the resume already shows strong evidence.")
        elif item.status == "adjacent":
            highlights.append(f"Frame adjacent evidence around {item.requirement} and explain the equivalent depth clearly.")
    if analysis.strengths:
        highlights.extend(analysis.strengths[:2])
    return highlights[:5]


def _gap_actions(
    evidence_map: list[JobRequirementEvidence],
    parsed_resume: ParsedResumeData,
    analysis: ResumeAnalysisResponse,
) -> list[str]:
    actions = [f"Add or strengthen proof for: {item.requirement}" for item in evidence_map if item.status == "missing"]
    if not parsed_resume.linkedin and not parsed_resume.github:
        actions.append("Add at least one professional profile or portfolio link before applying.")
    if not parsed_resume.summary:
        actions.append("Add a focused 2-3 line summary aligned to the target role.")
    if not _has_quantified_impact(parsed_resume):
        actions.append("Quantify results with numbers, percentages, scope, or business impact wherever possible.")
    if analysis.recommendations:
        actions.extend(analysis.recommendations[:2])
    return actions[:6]


def _build_tailoring_plan(
    parsed_resume: ParsedResumeData,
    analysis: ResumeAnalysisResponse,
    evidence_map: list[JobRequirementEvidence],
    role_title: str,
) -> TailoredSectionPlan:
    keyword_pack = []
    for item in evidence_map:
        keyword_pack.extend([skill for skill in _KNOWN_SKILLS if skill in item.requirement.casefold()])
    keyword_pack = _dedupe(keyword_pack)[:8]

    experience_priorities = []
    for item in evidence_map:
        if item.status in {"matched", "adjacent"} and item.evidence:
            experience_priorities.append(item.evidence)

    project_priorities = []
    for project in parsed_resume.projects:
        project_text = f"{project.name} {project.description} {' '.join(project.technologies)}".casefold()
        if any(keyword in project_text for keyword in keyword_pack):
            project_priorities.append(project.name)

    interview_proof_stories = []
    for item in evidence_map:
        if item.status == "matched":
            interview_proof_stories.append(f"Prepare a STAR story for: {item.requirement}")
        elif item.status == "adjacent":
            interview_proof_stories.append(f"Prepare a recovery answer for the gap in: {item.requirement}")

    bullet_suggestions = []
    for item in evidence_map[:4]:
        if item.status in {"matched", "adjacent"}:
            bullet_suggestions.append(
                TailoredBulletSuggestion(
                    section="experience",
                    anchor=item.requirement,
                    suggestion=f"Move the strongest bullet related to {item.requirement} higher in the resume and tighten it around outcomes.",
                )
            )

    summary_rewrite_guidance = (
        f"Rewrite the summary for the {role_title} role, mirror the strongest JD keywords, and lead with the most credible overlap from the resume."
        if role_title
        else "Rewrite the summary to mirror the strongest job-description keywords and emphasize proven strengths first."
    )

    return TailoredSectionPlan(
        summary_rewrite_guidance=summary_rewrite_guidance,
        skills_reordering=_prioritize_skills(parsed_resume, analysis, None)[:10],
        experience_priorities=experience_priorities[:5],
        project_priorities=project_priorities[:4],
        keyword_pack=keyword_pack,
        interview_proof_stories=interview_proof_stories[:5],
        bullet_suggestions=bullet_suggestions,
    )


def _build_recruiter_outreach(company: str, role_title: str, highlight_points: list[str]) -> str:
    first_highlight = highlight_points[0] if highlight_points else "my background aligns with the role requirements"
    company_text = company or "your team"
    role_text = role_title or "this opportunity"
    return (
        f"Hi, I came across the {role_text} opportunity at {company_text}. "
        f"My background aligns well with {first_highlight.lower()}. "
        f"I would love to be considered and would be happy to share a tailored resume or brief project examples."
    )


def _build_screening_answers(
    company: str,
    role_title: str,
    highlight_points: list[str],
    gap_actions: list[str],
    decision_label: str,
) -> list[LikelyScreeningAnswer]:
    company_text = company or "the company"
    role_text = role_title or "the role"
    strongest = highlight_points[0] if highlight_points else "the strongest overlap between my background and the role"
    gap_note = gap_actions[0] if gap_actions else "I would tailor my resume to the role before applying"
    return [
        LikelyScreeningAnswer(
            question="Why are you interested in this role?",
            answer=f"I am interested in the {role_text} role because it aligns with the work I want to keep building on, especially around {strongest.lower()}. The opportunity looks like a strong fit for both my current strengths and the next level of responsibility I want to take on.",
        ),
        LikelyScreeningAnswer(
            question="Why do you think you are a good fit?",
            answer=f"My profile already shows overlap with the role in areas such as {strongest.lower()}. I would tailor my application to highlight the most relevant projects, outcomes, and technical depth so the fit is clear and evidence-based.",
        ),
        LikelyScreeningAnswer(
            question="What would you emphasize to the hiring team?",
            answer=f"I would emphasize my ability to ramp quickly, communicate clearly, and connect my prior work to {company_text}'s needs. Given the current match, this is best positioned as: {decision_label}. {gap_note}",
        ),
    ]


def _build_interview_focus_areas(evidence_map: list[JobRequirementEvidence], tailoring_plan: TailoredSectionPlan) -> list[str]:
    focus = []
    for item in evidence_map:
        if item.status == "matched":
            focus.append(f"Prepare a concrete story for {item.requirement} using the evidence already on the resume.")
        elif item.status == "adjacent":
            focus.append(f"Be ready to explain how adjacent experience covers {item.requirement} in practice.")
        else:
            focus.append(f"Have an honest mitigation plan for the gap in {item.requirement}.")
    focus.extend(tailoring_plan.interview_proof_stories)
    return _dedupe(focus)[:6]


def _matched_search_title(role_title: str, role_family: str, analysis: ResumeAnalysisResponse) -> str:
    if role_title and any(word in role_title.casefold() for word in _ROLE_TITLE_WORDS):
        return role_title
    if role_family:
        return role_family
    return analysis.recommended_roles[0] if analysis.recommended_roles else analysis.current_role or "Target Role"


def _infer_role_family(text: str) -> str:
    lowered = text.casefold()
    if any(term in lowered for term in ["ai", "ml", "machine learning", "llm", "data scientist"]):
        return "AI Engineer"
    if any(term in lowered for term in ["data analyst", "analytics", "bi"]):
        return "Data Analyst"
    if any(term in lowered for term in ["frontend", "react", "ui"]):
        return "Frontend Developer"
    if any(term in lowered for term in ["backend", "api", "platform"]):
        return "Backend Developer"
    if any(term in lowered for term in ["product", "pm"]):
        return "Product Manager"
    return _normalize_whitespace(text) or "Technology Professional"


def _dedupe(values: list[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        clean = _normalize_whitespace(value)
        if not clean:
            continue
        key = clean.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(clean)
    return result


def _dedupe_strings(values: Iterable[str | None]) -> list[str]:
    return _dedupe([value or "" for value in values])


def _filter_custom_sections(custom_sections: list[CustomSectionItem]) -> list[CustomSectionItem]:
    blocked_titles = {
        "summary",
        "objective",
        "technical skills",
        "skills",
        "experience",
        "projects",
        "education",
        "certifications",
    }
    filtered: list[CustomSectionItem] = []
    seen_titles: set[str] = set()
    for section in custom_sections:
        title = _normalize_whitespace(section.title)
        content = _normalize_whitespace(section.content)
        if not title or not content:
            continue
        key = title.casefold()
        if key in blocked_titles or key in seen_titles:
            continue
        seen_titles.add(key)
        filtered.append(section)
    return filtered


def _normalize_tailored_section_order(section_order: list[str], custom_sections: list[CustomSectionItem]) -> list[str]:
    base = ["experience", "projects", "education", "certifications"]
    allowed_custom_ids = {section.id for section in custom_sections}
    normalized: list[str] = []
    for section_id in section_order:
        if section_id in base or section_id in allowed_custom_ids:
            if section_id not in normalized:
                normalized.append(section_id)
    for section_id in base:
        if section_id not in normalized:
            normalized.append(section_id)
    for section in custom_sections:
        if section.id not in normalized:
            normalized.append(section.id)
    return normalized


def _build_missing_prompts(parsed_resume: ParsedResumeData) -> list[str]:
    prompts = [
        None if parsed_resume.title else "I could not clearly detect your target role. Please share the exact job title you want to use on the resume.",
        None if parsed_resume.summary else "I could not detect a strong summary. Please provide a short 2-3 line professional summary.",
        None if (parsed_resume.linkedin or parsed_resume.github) else "I could not detect your LinkedIn or GitHub link clearly. Please share at least one profile link.",
        None if parsed_resume.education else "I could not detect your education details clearly. Please share your degree, college, location, and dates.",
        None if parsed_resume.skills else "I could not detect your skills clearly. Please share your main technical skills.",
    ]
    return [prompt for prompt in prompts if prompt]


def _prioritize_skills(parsed_resume: ParsedResumeData, analysis: ResumeAnalysisResponse, job_fit: JobFitResponse | None) -> list[str]:
    ordered = []
    if job_fit:
        ordered.extend(job_fit.tailoring_plan.keyword_pack)
        for item in job_fit.evidence_map:
            ordered.extend([skill for skill in _KNOWN_SKILLS if skill in item.requirement.casefold()])
    ordered.extend(parsed_resume.skills)
    ordered.extend(analysis.skills)
    pretty = []
    for skill in _dedupe(ordered):
        pretty.append(skill.title() if skill.islower() and skill not in {"sql", "aws", "gcp", "llm"} else skill.upper() if skill in {"sql", "aws", "gcp", "llm"} else skill)
    return pretty[:18]


def _order_experience(experience: list[ExperienceItem], job_fit: JobFitResponse | None) -> list[ExperienceItem]:
    if not job_fit or not experience:
        return experience
    keywords = " ".join(job_fit.tailoring_plan.keyword_pack).casefold()
    return sorted(
        experience,
        key=lambda item: _text_overlap_score(keywords, f"{item.role} {item.description} {item.company}".casefold()),
        reverse=True,
    )


def _order_projects(projects: list[ProjectItem], job_fit: JobFitResponse | None) -> list[ProjectItem]:
    if not job_fit or not projects:
        return projects
    keywords = " ".join(job_fit.tailoring_plan.keyword_pack).casefold()
    return sorted(
        projects,
        key=lambda item: _text_overlap_score(keywords, f"{item.name} {item.description} {' '.join(item.technologies)}".casefold()),
        reverse=True,
    )


def _compose_tailored_summary(
    parsed_resume: ParsedResumeData,
    analysis: ResumeAnalysisResponse,
    job_fit: JobFitResponse | None,
    target_role: str,
    company: str,
) -> str:
    if job_fit:
        keyword_phrase = ", ".join(job_fit.tailoring_plan.keyword_pack[:4])
        evidence_phrase = job_fit.top_match_reasons[0] if job_fit.top_match_reasons else analysis.summary
        company_suffix = f" for {company}" if company else ""
        return (
            f"{target_role} candidate with hands-on experience aligned to {keyword_phrase or 'the strongest requirements'}{company_suffix}. "
            f"Best evidence: {evidence_phrase}. "
            "Positioned for targeted applications with a resume tailored around proven outcomes and relevant technical depth."
        )[:900]
    if parsed_resume.summary:
        return parsed_resume.summary
    recommended = analysis.recommended_roles[0] if analysis.recommended_roles else target_role
    return (
        f"{recommended} profile with practical technical skills, project exposure, and resume content ready for ATS-friendly refinement. "
        "Focused on highlighting measurable impact, relevant tools, and clearer alignment to target roles."
    )


def _refine_description(
    description: str,
    target_role: str,
    company: str,
    job_fit: JobFitResponse | None,
    project_name: str = "",
) -> str:
    clean = _normalize_whitespace(description)
    if clean:
        return clean
    if job_fit and job_fit.tailoring_plan.keyword_pack:
        keywords = ", ".join(job_fit.tailoring_plan.keyword_pack[:3])
        subject = project_name or target_role or "project"
        return f"Built and delivered work relevant to {subject}, with emphasis on {keywords}."
    if company:
        return f"Delivered relevant work that can be positioned for opportunities at {company}."
    return f"Delivered relevant work aligned to {target_role or 'the target role'}."
