from __future__ import annotations

import csv
from pathlib import Path
from urllib.parse import urlparse

from backend.app.models.job_discovery import CompanySourceRecord
from backend.app.services.job_agent_persistence import JobAgentRepository


SUPPORTED_PROVIDER_HOSTS = {
    "ashby": "ashbyhq.com",
    "greenhouse": "greenhouse.io",
    "lever": "lever.co",
    "smartrecruiters": "smartrecruiters.com",
}
DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "company_sources_seed.csv"


def load_company_source_catalog(path: Path = DEFAULT_CATALOG_PATH) -> tuple[list[CompanySourceRecord], int]:
    sources: list[CompanySourceRecord] = []
    rejected = 0
    seen_urls: set[str] = set()
    seen_boards: set[tuple[str, str]] = set()
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            company = str(row.get("company_name") or "").strip()
            career_url = str(row.get("career_url") or "").strip().rstrip("/")
            provider = str(row.get("ats_provider") or "").strip().casefold()
            board = str(row.get("board_identifier") or "").strip()
            parsed = urlparse(career_url)
            host = (parsed.hostname or "").casefold()
            url_key = career_url.casefold()
            board_key = (provider, board.casefold())
            if (
                not company
                or provider not in SUPPORTED_PROVIDER_HOSTS
                or parsed.scheme != "https"
                or SUPPORTED_PROVIDER_HOSTS[provider] not in host
                or not board
                or url_key in seen_urls
                or board_key in seen_boards
            ):
                rejected += 1
                continue
            seen_urls.add(url_key)
            seen_boards.add(board_key)
            sources.append(CompanySourceRecord(
                company_name=company,
                company_domain=str(row.get("website_domain") or "").strip(),
                career_url=career_url,
                ats_provider=provider,
                board_identifier=board,
                discovered_from="bundled_company_source_catalog",
                verification_status="verification_pending",
                confidence=0.9,
                enabled=True,
                discovered_automatically=False,
                metadata_json={
                    "india_hiring": str(row.get("india_hiring") or "Unknown").strip(),
                    "source_last_verified": str(row.get("source_last_verified") or "").strip(),
                    "catalog": "100000_companies_career_links_india",
                },
            ))
    return sources, rejected


def import_company_source_catalog(repository: JobAgentRepository, path: Path = DEFAULT_CATALOG_PATH) -> dict[str, int]:
    if not repository.enabled:
        raise RuntimeError("Job discovery persistence is disabled.")
    sources, rejected = load_company_source_catalog(path)
    imported = repository.upsert_company_sources(sources)
    stats = repository.company_source_stats()
    return {
        "catalog_rows": len(sources),
        "imported": imported,
        "rejected": rejected,
        **stats,
    }
