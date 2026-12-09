from __future__ import annotations

import unittest

from backend.app.models.job_discovery import CompanySourceRecord
from backend.app.services.automatic_job_discovery import SmartRecruitersConnector
from backend.app.services.company_source_catalog import import_company_source_catalog, load_company_source_catalog
from backend.app.services.job_source_refresh import _is_india_relevant_location


class CompanySourceCatalogTests(unittest.TestCase):
    def test_bundled_catalog_contains_only_unique_supported_boards(self) -> None:
        sources, rejected = load_company_source_catalog()
        self.assertEqual(len(sources), 13_488)
        self.assertEqual(rejected, 0)
        self.assertEqual(
            {source.ats_provider for source in sources},
            {"ashby", "greenhouse", "lever", "smartrecruiters"},
        )
        self.assertEqual(
            len({(source.ats_provider, source.board_identifier.casefold()) for source in sources}),
            len(sources),
        )

    def test_catalog_import_delegates_to_idempotent_repository_upsert(self) -> None:
        class FakeRepository:
            enabled = True

            def __init__(self) -> None:
                self.sources = []

            def upsert_company_sources(self, sources):
                self.sources = sources
                return len(sources)

            def company_source_stats(self):
                return {"total_sources": len(self.sources), "enabled_sources": len(self.sources)}

        repository = FakeRepository()
        result = import_company_source_catalog(repository)  # type: ignore[arg-type]
        self.assertEqual(result["imported"], 13_488)
        self.assertEqual(result["total_sources"], 13_488)

    def test_smartrecruiters_detail_is_normalized(self) -> None:
        source = CompanySourceRecord(
            company_name="Acme",
            career_url="https://careers.smartrecruiters.com/acme",
            ats_provider="smartrecruiters",
            board_identifier="acme",
        )
        raw = {
            "id": "job-1",
            "name": "Software Engineer",
            "ref": "https://jobs.smartrecruiters.com/acme/job-1",
            "releasedDate": "2026-08-01T10:00:00Z",
            "location": {"city": "Bengaluru", "region": "Karnataka", "country": "India"},
            "department": {"label": "Engineering"},
            "typeOfEmployment": "Full-time",
            "jobAd": {
                "sections": {
                    "jobDescription": {"text": "Build reliable Python services."},
                    "qualifications": {"text": "Python and SQL are required."},
                }
            },
        }
        job = SmartRecruitersConnector().normalize_job(raw, source)
        self.assertEqual(job.title, "Software Engineer")
        self.assertIn("Bengaluru", job.location)
        self.assertIn("Python", job.description)
        self.assertEqual(job.apply_url, raw["ref"])

    def test_india_location_filter(self) -> None:
        self.assertTrue(_is_india_relevant_location("Bangalore, Karnataka, IN"))
        self.assertTrue(_is_india_relevant_location("Hyderabad, India"))
        self.assertFalse(_is_india_relevant_location("Austin, Texas, United States"))


if __name__ == "__main__":
    unittest.main()
