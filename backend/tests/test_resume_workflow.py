from __future__ import annotations

from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

from backend.app.models.job_agent import (
    JobReportRow,
    JobPosting,
    JobSearchResponse,
    ResumeChangeSuggestion,
    ResumeFinalizeRequest,
    ResumeOptimizationTarget,
    ResumeFieldEvidence,
    ResumeVerificationRequest,
    ResumeSuggestionDecision,
    TailoredResumeExportRequest,
)
from backend.app.models.resume import EducationItem, ExperienceItem, OptimizedResume, ParsedResumeData, ResumeRequest
from backend.app.services.ai_optimizer import FallbackResumeOptimizer, HybridResumeOptimizer
from backend.app.services.job_agent import (
    JobAgentService,
    _extract_job_posting_schema,
    _experience_filter_matches,
    _diversify_jobs_by_company,
    _job_schema_is_expired,
    _is_safe_public_job_url,
    _normalize_salary_display,
    _role_title_matches,
    _select_best_job_link,
)
from backend.app.services.resume_template_registry import ResumeTemplateRegistry
from backend.app.services.resume_workflow import ResumeWorkflowService, _default_evidence
from backend.app.services.automatic_job_discovery import (
    AshbyConnector,
    GreenhouseConnector,
    LeverConnector,
    deduplicate_jobs,
    detect_ats_provider,
    generate_search_queries,
    hard_filter_job,
    match_resume_to_job,
)
from backend.app.models.job_discovery import CompanySourceRecord, NormalizedJobPosting
from backend.app.api.routes.job_agent import (
    _apply_daily_delivery_limit,
    _in_memory_applied_jobs,
    _in_memory_daily_deliveries,
    _save_verified_search_results,
    reset_job_agent,
)
from backend.app.core.config import _normalize_latex_engine


def sample_resume() -> ParsedResumeData:
    return ParsedResumeData(
        name="Asha Rao",
        email="asha@example.com",
        phone="9876543210",
        title="Software Engineer",
        summary="Software engineer building reliable web applications with Python and React.",
        skills=["Python", "React"],
        experience=[ExperienceItem(company="Acme", role="Engineer", dates="2023 - Present", description="Built web APIs")],
        education=[EducationItem(degree="B.Tech", university="Example University", dates="2019 - 2023")],
        section_order=["experience", "education"],
    )


class ResumeWorkflowTests(unittest.TestCase):
    def test_windows_miktex_path_falls_back_to_pdflatex_on_linux(self) -> None:
        with patch("backend.app.core.config.os.name", "posix"):
            engine = _normalize_latex_engine(r"C:\MiKTeX\miktex\bin\x64\pdflatex.exe")
        self.assertEqual(engine, "pdflatex")

    def test_ai_optimizer_cannot_expand_user_approved_title(self) -> None:
        class ExpandingOptimizer:
            def optimize(self, payload):
                return OptimizedResume(headline="Software Engineer specialized in AI and Generative AI solutions"), True

        optimizer = HybridResumeOptimizer.__new__(HybridResumeOptimizer)
        optimizer.azure = ExpandingOptimizer()
        optimizer.fallback = FallbackResumeOptimizer()
        payload = ResumeRequest(name="Asha Rao", title="Software Engineer")

        optimized, used_ai = optimizer.optimize(payload)

        self.assertTrue(used_ai)
        self.assertEqual(optimized.headline, "Software Engineer")

    def test_fallback_confidence_is_calculated_per_field(self) -> None:
        resume = sample_resume()
        source = "Asha Rao\nasha@example.com\nSoftware Engineer\nSkills: Python, React\nAcme | Engineer | 2023 - Present"
        fields = _default_evidence(resume, source, "basic_parser")
        scores = {item.field_path: item.confidence for item in fields}
        self.assertNotEqual(scores["name"], scores["summary"])
        self.assertGreater(scores["email"], 0.7)
        self.assertLess(scores["experience.0.description"], scores["experience.0.role"])

    def test_low_confidence_required_field_requires_verification(self) -> None:
        resume = sample_resume().model_copy(update={"experience": [], "education": []})
        request = ResumeVerificationRequest(
            verified_resume=resume,
            evidence_fields=[ResumeFieldEvidence(field_path="name", value=resume.name, confidence=0.4, required=True)],
        )
        result = ResumeWorkflowService.__new__(ResumeWorkflowService).verify(request)
        self.assertFalse(result.can_continue)
        self.assertIn("name", result.unresolved_required_fields)

        request.evidence_fields[0].verified = True
        verified = ResumeWorkflowService.__new__(ResumeWorkflowService).verify(request)
        self.assertTrue(verified.can_continue)

    def test_only_accepted_changes_are_applied(self) -> None:
        resume = sample_resume()
        suggestions = [
            ResumeChangeSuggestion(change_id="title_1", section="headline", field_path="title", before=resume.title, after="Backend Engineer", reason="Closer role alignment", evidence=["Built web APIs"], confidence=0.9),
            ResumeChangeSuggestion(change_id="summary_1", section="summary", field_path="summary", before=resume.summary, after="Rejected summary", reason="Rewrite", evidence=[resume.summary], confidence=0.9),
        ]
        request = ResumeFinalizeRequest(
            verified_resume=resume,
            suggestions=suggestions,
            decisions=[
                ResumeSuggestionDecision(change_id="title_1", status="accepted"),
                ResumeSuggestionDecision(change_id="summary_1", status="rejected"),
            ],
            target=ResumeOptimizationTarget(target_role="Backend Engineer"),
        )
        result = ResumeWorkflowService.__new__(ResumeWorkflowService).finalize(request)
        self.assertEqual(result.final_resume.title, "Backend Engineer")
        self.assertEqual(result.final_resume.summary, resume.summary)
        self.assertEqual(result.approved_change_ids, ["title_1"])

    def test_unverified_new_metric_blocks_generation(self) -> None:
        resume = sample_resume()
        suggestion = ResumeChangeSuggestion(
            change_id="metric_1", section="experience", field_path="experience.0.description",
            before="Built web APIs", after="Built web APIs serving 50,000 users", reason="Adds impact",
            evidence=["Built web APIs"], confidence=0.8,
        )
        request = ResumeFinalizeRequest(
            verified_resume=resume,
            suggestions=[suggestion],
            decisions=[ResumeSuggestionDecision(change_id="metric_1", status="accepted")],
            target=ResumeOptimizationTarget(target_role="Backend Engineer"),
        )
        result = ResumeWorkflowService.__new__(ResumeWorkflowService).finalize(request)
        self.assertFalse(result.can_generate)
        self.assertEqual(result.validation.factual_status, "blocked")

    def test_quality_score_has_required_100_point_breakdown(self) -> None:
        request = ResumeFinalizeRequest(
            verified_resume=sample_resume(), suggestions=[], decisions=[],
            target=ResumeOptimizationTarget(target_role="Software Engineer"),
        )
        result = ResumeWorkflowService.__new__(ResumeWorkflowService).finalize(request)
        self.assertEqual(sum(item.maximum for item in result.validation.categories), 100)
        self.assertEqual(result.validation.score, sum(item.score for item in result.validation.categories))

    def test_export_request_never_inserts_fake_contacts(self) -> None:
        resume = sample_resume().model_copy(update={"email": "", "phone": ""})
        service = JobAgentService.__new__(JobAgentService)
        payload = TailoredResumeExportRequest(parsed_resume=resume, final_resume=resume, target_role="Software Engineer")
        built = service._build_tailored_resume_request(payload)
        self.assertEqual(built.email, "")
        self.assertEqual(built.phone, "")
        self.assertNotIn("candidate@example.com", built.model_dump_json())

    def test_latex_template_uses_classic_docx_fallback_for_both_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            template_path = Path(temp_dir) / "resume_template.docx"
            template_path.write_bytes(b"docx-template")
            registry = ResumeTemplateRegistry(SimpleNamespace(template_path=template_path))

            path, status, reason = registry.resolve_docx_template_path(
                {
                    "engine": "latex",
                    "template_root": "latex/classic_ats",
                    "entrypoint": "main.tex.j2",
                },
            )

            self.assertEqual(path, template_path)
            self.assertEqual(status, "fallback")
            self.assertIn("Classic ATS DOCX", reason)

    def test_job_discovery_prefers_direct_ats_link(self) -> None:
        link, source = _select_best_job_link(
            {
                "share_link": "https://www.google.com/search?q=job",
                "apply_options": [
                    {"title": "LinkedIn", "link": "https://www.linkedin.com/jobs/view/123"},
                    {"title": "Company careers", "link": "https://jobs.lever.co/acme/abc-123"},
                ],
            },
        )
        self.assertEqual(link, "https://jobs.lever.co/acme/abc-123")
        self.assertEqual(source, "Company careers")

    def test_job_posting_schema_and_expiry_are_verified(self) -> None:
        page = """
        <html><script type="application/ld+json">
        {"@context":"https://schema.org","@type":"JobPosting","title":"AI Engineer",
         "validThrough":"2020-01-01T00:00:00Z",
         "hiringOrganization":{"@type":"Organization","name":"Acme"}}
        </script></html>
        """
        schema = _extract_job_posting_schema(page)
        self.assertEqual(schema["title"], "AI Engineer")
        self.assertTrue(_job_schema_is_expired(schema))

    def test_role_verification_rejects_unrelated_ai_listing(self) -> None:
        self.assertTrue(_role_title_matches("Generative AI Engineer", "Generative AI Engineer"))
        self.assertFalse(
            _role_title_matches(
                "Generative AI Engineer",
                "GTM Intern AI SaaS",
                "Sales and go-to-market internship for an AI software company.",
            ),
        )

    def test_search_queries_include_related_roles_and_ats_sites(self) -> None:
        queries = generate_search_queries(
            "Generative AI Engineer",
            "Bengaluru",
            ["Python", "RAG", "FastAPI"],
            "1-3",
            "Hybrid",
        )
        self.assertTrue(any("LLM Engineer" in query for query in queries))
        self.assertTrue(any("site:boards.greenhouse.io" in query for query in queries))
        self.assertTrue(any("site:jobs.lever.co" in query for query in queries))
        self.assertFalse(any("500000 LPA" in query for query in queries))

    def test_annual_salary_number_is_not_labeled_as_500000_lpa(self) -> None:
        self.assertEqual(_normalize_salary_display("500000"), "5 LPA")

    def test_ats_provider_detection(self) -> None:
        self.assertEqual(detect_ats_provider("https://boards.greenhouse.io/acme/jobs/123"), "greenhouse")
        self.assertEqual(detect_ats_provider("https://jobs.lever.co/acme/123"), "lever")
        self.assertEqual(detect_ats_provider("https://jobs.ashbyhq.com/acme/123"), "ashby")

    def test_ssrf_protection_rejects_private_targets(self) -> None:
        self.assertFalse(_is_safe_public_job_url("http://127.0.0.1/admin"))
        self.assertFalse(_is_safe_public_job_url("http://10.0.0.10/jobs"))
        self.assertFalse(_is_safe_public_job_url("file:///etc/passwd"))
        self.assertTrue(_is_safe_public_job_url("https://jobs.lever.co/acme/123"))

    def test_provider_normalization_does_not_invent_missing_values(self) -> None:
        source = CompanySourceRecord(
            company_name="Acme",
            career_url="https://boards.greenhouse.io/acme",
            ats_provider="greenhouse",
            board_identifier="acme",
            confidence=0.98,
        )
        greenhouse = GreenhouseConnector().normalize_job(
            {
                "id": 123,
                "title": "AI Engineer",
                "location": {"name": "Bengaluru"},
                "content": "<p>Python and RAG are required. Build production AI systems.</p>",
                "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
            },
            source,
        )
        self.assertEqual(greenhouse.source_job_id, "123")
        self.assertIsNone(greenhouse.salary_min)
        self.assertIn("python", greenhouse.required_skills)

        lever_source = source.model_copy(update={"career_url": "https://jobs.lever.co/acme", "ats_provider": "lever"})
        lever = LeverConnector().normalize_job(
            {
                "id": "abc",
                "text": "LLM Engineer",
                "categories": {"location": "Remote", "commitment": "Full-time"},
                "descriptionPlain": "Experience with Python is required.",
                "hostedUrl": "https://jobs.lever.co/acme/abc",
            },
            lever_source,
        )
        self.assertEqual(lever.employment_type, "Full-time")
        self.assertEqual(lever.location, "Remote")

        ashby_source = source.model_copy(update={"career_url": "https://jobs.ashbyhq.com/acme", "ats_provider": "ashby"})
        ashby = AshbyConnector().normalize_job(
            {
                "jobId": "ash-1",
                "title": "Applied AI Engineer",
                "location": "Bengaluru",
                "descriptionHtml": "<p>FastAPI preferred. Python required.</p>",
                "jobUrl": "https://jobs.ashbyhq.com/acme/ash-1",
            },
            ashby_source,
        )
        self.assertEqual(ashby.source_job_id, "ash-1")
        self.assertIn("fastapi", ashby.preferred_skills)

    def test_deduplication_keeps_official_high_confidence_record(self) -> None:
        base = NormalizedJobPosting(
            source_job_id="123",
            company_name="Acme",
            company_domain="acme.com",
            title="AI Engineer",
            normalized_title="ai engineer",
            location="Bengaluru",
            description="Build AI systems with Python.",
            apply_url="https://jobs.lever.co/acme/123",
            source_url="https://jobs.lever.co/acme/123",
            ats_provider="lever",
            source_confidence=0.98,
        )
        duplicate = base.model_copy(update={"source_url": "https://linkedin.com/jobs/999", "source_confidence": 0.6})
        result = deduplicate_jobs([duplicate, base])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].source_confidence, 0.98)

    def test_verified_search_persists_company_job_and_tracker(self) -> None:
        class FakeRepository:
            enabled = True

            def __init__(self) -> None:
                self.discovered = []
                self.tracker = []

            def upsert_discovered_jobs(self, user_id, jobs):
                self.discovered = [user_id, jobs]

            def upsert_tracker_rows(self, user_id, rows):
                self.tracker = [user_id, rows]

        repository = FakeRepository()
        response = JobSearchResponse(
            query="AI Engineer",
            location="Bengaluru",
            verified_count=1,
            jobs=[JobPosting(
                title="AI Engineer",
                company="Acme",
                location="Bengaluru",
                description="Build AI systems.",
                url="https://jobs.lever.co/acme/123",
                source="Lever",
                verification_status="verified_active",
            )],
        )
        _save_verified_search_results(response, 42, repository)
        self.assertEqual(repository.discovered[0], 42)
        self.assertEqual(repository.tracker[1][0]["company"], "Acme")
        self.assertEqual(response.persistence_status, "saved")

    def test_discovery_failure_returns_no_fake_jobs_and_separate_links(self) -> None:
        service = JobAgentService.__new__(JobAgentService)
        service.settings = SimpleNamespace(serpapi_key=None)
        response = service.search_jobs("AI Engineer", "Bengaluru", "1-3")
        self.assertEqual(response.jobs, [])
        self.assertEqual(response.verified_count, 0)
        self.assertIn("LinkedIn", response.source_urls)
        self.assertIn("separately", response.message)

    def test_experience_filter_rejects_abbreviated_range_in_title(self) -> None:
        title_and_description = (
            "Software Engineer - Supply Chain, ERP | 4 to 8 yrs - BLR. "
            "Join the engineering team and build supply-chain systems."
        )
        self.assertFalse(_experience_filter_matches("0-1", title_and_description))
        self.assertTrue(_experience_filter_matches("5-8", title_and_description))

    def test_experience_filter_supports_hyphen_plus_and_year_abbreviations(self) -> None:
        self.assertFalse(_experience_filter_matches("0-1", "Backend Engineer - 3-5 years"))
        self.assertFalse(_experience_filter_matches("1-3", "Minimum 4+ yrs of experience required"))
        self.assertTrue(_experience_filter_matches("3-5", "At least 3 yr experience required"))

    def test_entry_level_filter_rejects_obvious_senior_titles_without_years(self) -> None:
        self.assertFalse(_experience_filter_matches("0-1", "Senior Software Engineer. Build APIs."))
        self.assertFalse(_experience_filter_matches("0-1", "Staff Software Engineer. Build platforms."))
        self.assertFalse(_experience_filter_matches("0-1", "Software Engineer II. Build services."))
        self.assertTrue(_experience_filter_matches("0-1", "Junior Software Engineer. Build services."))
        self.assertTrue(_experience_filter_matches("3-5", "Senior Software Engineer. Build APIs."))

    def test_cached_jobs_are_filtered_by_selected_experience(self) -> None:
        service = JobAgentService.__new__(JobAgentService)
        jobs = [
            JobPosting(
                title="Junior Software Engineer",
                company="Acme",
                location="Bengaluru",
                description="Entry-level role for 0 to 1 years of experience.",
                url="https://jobs.lever.co/acme/junior",
                source="Lever",
                verification_status="verified_active",
            ),
            JobPosting(
                title="Software Engineer | 4 to 8 yrs",
                company="Example",
                location="Bengaluru",
                description="Build enterprise systems.",
                url="https://jobs.lever.co/example/senior",
                source="Lever",
                verification_status="verified_active",
            ),
        ]
        filtered = service.filter_jobs_by_experience(jobs, "0-1")
        self.assertEqual([job.title for job in filtered], ["Junior Software Engineer"])

    def test_daily_delivery_is_capped_at_ten_per_user(self) -> None:
        _in_memory_daily_deliveries.clear()
        repository = SimpleNamespace(enabled=False)
        jobs = [
            JobPosting(
                title=f"AI Engineer {index}",
                company="Acme",
                location="Bengaluru",
                description="Build AI systems.",
                url=f"https://jobs.lever.co/acme/{index}",
                source="Lever",
                verification_status="verified_active",
            )
            for index in range(12)
        ]
        response = JobSearchResponse(query="AI Engineer", location="Bengaluru", jobs=jobs, verified_count=12)
        _apply_daily_delivery_limit(response, 99, repository)
        self.assertEqual(response.total, 10)
        self.assertEqual(response.delivered_today, 10)
        self.assertEqual(response.daily_limit, 10)

    def test_daily_delivery_does_not_replay_a_previous_role(self) -> None:
        _in_memory_daily_deliveries.clear()
        repository = SimpleNamespace(enabled=False)
        gen_ai = JobPosting(
            title="Generative AI Engineer",
            company="Acme",
            location="Bengaluru",
            description="Build AI systems.",
            url="https://jobs.lever.co/acme/gen-ai",
            source="Lever",
            verification_status="verified_active",
        )
        android = JobPosting(
            title="Android Developer",
            company="Example",
            location="Bengaluru",
            description="Build Android applications.",
            url="https://jobs.lever.co/example/android",
            source="Lever",
            verification_status="verified_active",
        )
        first = JobSearchResponse(
            query="Generative AI Engineer", location="Bengaluru", jobs=[gen_ai], verified_count=1
        )
        _apply_daily_delivery_limit(first, 99, repository)
        second = JobSearchResponse(
            query="Android Developer", location="Bengaluru", jobs=[android], verified_count=1
        )
        _apply_daily_delivery_limit(second, 99, repository)

        self.assertEqual([job.title for job in second.jobs], ["Android Developer"])
        self.assertEqual(second.delivered_today, 1)

    def test_entry_level_discovery_queries_are_prioritized(self) -> None:
        queries = generate_search_queries(
            "Software Engineer",
            "Bengaluru",
            experience="0-1",
        )
        first_queries = " ".join(queries[:6]).casefold()
        self.assertIn("fresher", first_queries)
        self.assertIn("junior software engineer", first_queries)
        self.assertIn("entry level software engineer", first_queries)

    def test_job_results_prefer_distinct_companies(self) -> None:
        jobs = [
            JobPosting(title="Engineer I", company="Acme", location="India", url="https://acme.example/1", source="Careers"),
            JobPosting(title="Engineer II", company="Acme", location="India", url="https://acme.example/2", source="Careers"),
            JobPosting(title="Engineer", company="Example", location="India", url="https://example.com/1", source="Careers"),
        ]
        diversified = _diversify_jobs_by_company(jobs, 3)
        self.assertEqual([job.company for job in diversified], ["Acme", "Example", "Acme"])

    def test_reset_clears_in_memory_delivery_and_applied_state(self) -> None:
        _in_memory_daily_deliveries[(99, "2026-08-01")] = [{"url": "https://example.com/job"}]
        _in_memory_applied_jobs[99] = {"https://example.com/job"}
        response = reset_job_agent(
            current_user=SimpleNamespace(id=99),
            repository=SimpleNamespace(enabled=False),
        )
        self.assertEqual(response["status"], "reset")
        self.assertNotIn(99, _in_memory_applied_jobs)
        self.assertFalse(any(key[0] == 99 for key in _in_memory_daily_deliveries))

    def test_applied_job_is_hidden_and_top_ten_is_refilled(self) -> None:
        _in_memory_daily_deliveries.clear()
        _in_memory_applied_jobs.clear()
        repository = SimpleNamespace(enabled=False)
        jobs = [
            JobPosting(
                title=f"AI Engineer {index}",
                company="Acme",
                location="Bengaluru",
                description="Build AI systems.",
                url=f"https://jobs.lever.co/acme/{index}",
                source="Lever",
                verification_status="verified_active",
            )
            for index in range(11)
        ]
        first = JobSearchResponse(query="AI Engineer", location="Bengaluru", jobs=jobs, verified_count=11)
        _apply_daily_delivery_limit(first, 99, repository)
        _in_memory_applied_jobs[99] = {jobs[0].url}
        second = JobSearchResponse(query="AI Engineer", location="Bengaluru", jobs=jobs, verified_count=11)
        _apply_daily_delivery_limit(second, 99, repository)

        self.assertEqual(len(second.jobs), 10)
        self.assertNotIn(jobs[0].url, {job.url for job in second.jobs})
        self.assertIn(jobs[10].url, {job.url for job in second.jobs})
        _in_memory_applied_jobs.clear()

    def test_discovered_ats_board_expands_to_matching_company_jobs(self) -> None:
        service = JobAgentService.__new__(JobAgentService)
        candidate = JobPosting(
            title="Generative AI Engineer",
            company="Acme",
            location="Bengaluru",
            description="Build GenAI systems.",
            url="https://jobs.lever.co/acme/seed",
            source="Lever",
        )
        raw_jobs = [
            {
                "id": f"job-{index}",
                "text": f"AI Engineer {index}",
                "categories": {"location": "Bengaluru", "commitment": "Full-time"},
                "descriptionPlain": "Build generative AI and RAG systems with Python. Python is required.",
                "hostedUrl": f"https://jobs.lever.co/acme/job-{index}",
            }
            for index in range(5)
        ]
        with patch("backend.app.services.job_agent.fetch_public_ats_jobs", return_value=raw_jobs):
            expanded = service._expand_official_ats_candidates(
                [candidate],
                role="Generative AI Engineer",
                location="Bengaluru",
                work_mode="",
                experience="0-3",
                job_type="Full-time",
                limit=20,
            )
        self.assertEqual(len(expanded), 6)
        self.assertTrue(all(job.ats_provider == "lever" for job in expanded[1:]))

    def test_official_ats_feed_job_does_not_depend_on_html_page_fetch(self) -> None:
        service = JobAgentService.__new__(JobAgentService)
        candidate = JobPosting(
            title="Software Engineer",
            company="Acme",
            location="Bengaluru",
            description="Full-time software engineering role using Python and JavaScript.",
            url="https://jobs.lever.co/acme/software-engineer-123",
            source="Lever",
            posted_at="today",
            salary="6 LPA",
            ats_provider="lever",
            source_confidence=0.95,
            verification_status="recently_active",
        )

        with patch("backend.app.services.job_agent.urlopen") as page_fetch:
            verified = service._verify_job_candidate(
                candidate,
                role="Software Engineer",
                location="Bengaluru",
                work_mode="",
                job_type="Full-time",
                experience="0-1",
                salary_range="6 LPA",
                date_posted="3 days",
            )

        page_fetch.assert_not_called()
        self.assertIsNotNone(verified)
        self.assertEqual(verified.verification_status, "verified_active")
        self.assertIn("official public Lever job-board feed", verified.verification_reason)

    def test_blocked_direct_company_job_is_kept_as_recently_listed(self) -> None:
        service = JobAgentService.__new__(JobAgentService)
        direct = JobPosting(
            title="Software Engineer",
            company="Acme",
            location="Bengaluru, India",
            description="Build full-time Python services and web applications.",
            url="https://acme.wd1.myworkdayjobs.com/en-US/careers/job/123",
            source="Workday",
            posted_at="2 days ago",
        )
        aggregator = direct.model_copy(update={"url": "https://in.trabajo.org/job/456"})

        results = service._add_recently_listed_direct_candidates(
            [],
            [direct, aggregator],
            role="Software Engineer",
            location="Bengaluru",
            work_mode="",
            experience="0-1",
            salary_range="6 LPA",
            date_posted="Week",
            limit=10,
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].verification_status, "recently_active")
        self.assertIn("Google Jobs", results[0].verification_reason)

    def test_custom_company_domain_is_expanded_automatically(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, _limit):
                return b'{"organic_results":[{"title":"AI Engineer - HPE","link":"https://careers.hpe.com/us/en/job/123/ai-engineer","snippet":"Build generative AI systems in Bengaluru"}]}'

        service = JobAgentService.__new__(JobAgentService)
        candidate = JobPosting(
            title="Generative AI Engineer",
            company="HPE",
            location="Bengaluru",
            description="Build AI systems.",
            url="https://careers.hpe.com/us/en/job/seed/generative-ai-engineer",
            source="HPE careers",
        )
        with patch("backend.app.services.job_agent.urlopen", return_value=FakeResponse()):
            expanded = service._expand_custom_company_domains(
                "test-key",
                [candidate],
                role="Generative AI Engineer",
                location="Bengaluru",
                limit=10,
            )
        self.assertEqual(len(expanded), 2)
        self.assertEqual(expanded[1].company, "HPE")

    def test_hard_filter_and_deterministic_evidence_score(self) -> None:
        resume = sample_resume().model_copy(update={
            "skills": ["Python", "RAG", "FastAPI"],
            "projects": [],
            "location": "Bengaluru",
        })
        job = NormalizedJobPosting(
            company_name="Acme",
            title="Generative AI Engineer",
            normalized_title="generative ai engineer",
            location="Bengaluru",
            work_mode="hybrid",
            description="Python and RAG are required. FastAPI is preferred. Build production RAG systems.",
            required_skills=["python", "rag"],
            preferred_skills=["fastapi"],
            responsibilities=["Build production RAG systems"],
            apply_url="https://jobs.lever.co/acme/123",
            verification_status="verified_active",
            source_confidence=0.98,
        )
        self.assertTrue(hard_filter_job(job, "Generative AI Engineer", location="Bengaluru", work_mode="Hybrid"))
        match = match_resume_to_job(resume, job)
        self.assertEqual(sum(match.breakdown.values()), match.score)
        self.assertEqual(match.required_matched, 2)
        self.assertTrue(any(item.resume_evidence for item in match.evidence if item.match_status == "matched"))

    def test_xlsx_is_real_and_formatted(self) -> None:
        rows = [JobReportRow(
            company_name="Acme",
            job_title="Engineer",
            job_link="https://example.com/job",
            career_page="https://example.com/careers",
            required_skills=["Python"],
            preferred_skills=["FastAPI"],
            last_verified="2026-07-25T10:00:00Z",
            resume_match_score=88,
        )]
        content = JobAgentService.__new__(JobAgentService).build_job_report_xlsx(rows)
        workbook = load_workbook(BytesIO(content))
        sheet = workbook["Matching Jobs"]
        self.assertEqual(sheet.freeze_panes, "A2")
        self.assertTrue(sheet.auto_filter.ref)
        self.assertEqual(sheet["C2"].hyperlink.target, "https://example.com/job")
        self.assertEqual(sheet["D2"].hyperlink.target, "https://example.com/careers")
        self.assertEqual(sheet["K2"].value, 88)


if __name__ == "__main__":
    unittest.main()
