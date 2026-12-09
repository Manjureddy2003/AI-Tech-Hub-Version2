from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen

from backend.app.models.job_discovery import CompanySourceRecord
from backend.app.services.automatic_job_discovery import connector_for_url, deduplicate_jobs
from backend.app.services.job_agent_persistence import JobAgentRepository

logger = logging.getLogger(__name__)


class JobSourceRefreshService:
    """Scheduler-callable refresh worker for automatically discovered ATS sources."""

    def __init__(self, repository: JobAgentRepository) -> None:
        self.repository = repository

    def refresh_due_sources(self, limit: int = 50) -> dict[str, int]:
        sources = self.repository.list_due_company_sources(limit=limit)
        refreshed = failed = jobs_saved = 0
        for raw_source in sources:
            source = CompanySourceRecord(
                id=str(raw_source["id"]),
                company_name=raw_source.get("company_name") or "",
                company_domain=raw_source.get("company_domain") or "",
                career_url=raw_source.get("career_url") or "",
                ats_provider=raw_source.get("ats_provider") or "custom",
                board_identifier=raw_source.get("board_identifier") or "",
                discovered_from=raw_source.get("discovered_from") or "",
                verification_status=raw_source.get("verification_status") or "verification_pending",
                confidence=float(raw_source.get("confidence") or 0) / 100,
                enabled=bool(raw_source.get("enabled", True)),
                metadata_json=raw_source.get("metadata_json") or {},
            )
            try:
                raw_jobs = self._fetch_source(source)
                connector = connector_for_url(source.career_url)
                normalized = deduplicate_jobs([
                    connector.normalize_job(item, source)
                    for item in raw_jobs
                    if isinstance(item, dict)
                ])
                active = []
                for job in normalized:
                    catalog_is_india_focused = source.metadata_json.get("catalog") == "100000_companies_career_links_india"
                    if connector.verify_job(job) and (
                        not catalog_is_india_focused or _is_india_relevant_location(job.location)
                    ):
                        job.verification_status = "verified_active"
                        active.append(job)
                self.repository.upsert_discovered_jobs(0, active)
                self.repository.mark_source_refresh(source.id, True, {"jobs_seen": len(active)})
                jobs_saved += len(active)
                refreshed += 1
            except Exception as exc:
                failed += 1
                logger.exception("Company source refresh failed for %s: %s", source.career_url, exc)
                self.repository.mark_source_refresh(source.id, False, {"error_type": type(exc).__name__})
        return {"sources_checked": len(sources), "sources_refreshed": refreshed, "sources_failed": failed, "jobs_saved": jobs_saved}

    def _fetch_source(self, source: CompanySourceRecord) -> list[dict[str, Any]]:
        return fetch_public_ats_jobs(source)


def fetch_public_ats_jobs(source: CompanySourceRecord) -> list[dict[str, Any]]:
    board = quote(source.board_identifier, safe="")
    urls = {
        "greenhouse": f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true",
        "lever": f"https://api.lever.co/v0/postings/{board}?mode=json",
        "ashby": f"https://api.ashbyhq.com/posting-api/job-board/{board}",
        "smartrecruiters": f"https://api.smartrecruiters.com/v1/companies/{board}/postings",
    }
    if source.ats_provider not in urls or not board:
        raise ValueError("This source does not expose a supported public board feed.")
    request = Request(
        urls[source.ats_provider],
        headers={"User-Agent": "CareerOpsJobVerifier/1.0", "Accept": "application/json"},
    )  # noqa: S310
    with urlopen(request, timeout=15) as response:
        if getattr(response, "status", 200) != 200:
            raise ValueError(f"ATS feed returned HTTP {getattr(response, 'status', 0)}")
        body = response.read(5_000_001)
    if len(body) > 5_000_000:
        raise ValueError("ATS response exceeded the configured safety limit.")
    payload = json.loads(body.decode("utf-8"))
    if isinstance(payload, list):
        return payload
    for key in ["jobs", "content", "postings"]:
        if isinstance(payload.get(key), list):
            jobs = payload[key]
            if source.ats_provider == "smartrecruiters":
                return _fetch_smartrecruiters_details(source, jobs)
            return jobs
    return []


def _fetch_smartrecruiters_details(source: CompanySourceRecord, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    detailed: list[dict[str, Any]] = []
    india_focused = source.metadata_json.get("catalog") == "100000_companies_career_links_india"
    for item in jobs[:100]:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        location = item.get("location") or {}
        location_text = " ".join(str(value or "") for value in location.values()) if isinstance(location, dict) else str(location)
        if india_focused and not _is_india_relevant_location(location_text):
            continue
        detail_url = (
            f"https://api.smartrecruiters.com/v1/companies/"
            f"{quote(source.board_identifier, safe='')}/postings/{quote(str(item['id']), safe='')}"
        )
        request = Request(detail_url, headers={"User-Agent": "CareerOpsJobVerifier/1.0", "Accept": "application/json"})  # noqa: S310
        try:
            with urlopen(request, timeout=15) as response:
                body = response.read(1_000_001)
            if len(body) <= 1_000_000:
                detailed.append(json.loads(body.decode("utf-8")))
        except Exception as exc:
            logger.info("SmartRecruiters posting detail unavailable for %s: %s", item.get("id"), exc)
    return detailed


def _is_india_relevant_location(value: str) -> bool:
    normalized = (value or "").casefold().replace("bangalore", "bengaluru")
    markers = {
        "india", "bengaluru", "hyderabad", "pune", "chennai", "gurugram", "gurgaon",
        "noida", "mumbai", "delhi", "karnataka", "telangana", "tamil nadu", "maharashtra",
        "kolkata", "ahmedabad", "kochi", "cochin",
    }
    return any(marker in normalized for marker in markers)
