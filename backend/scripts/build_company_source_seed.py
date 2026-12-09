from __future__ import annotations

import argparse
import csv
from pathlib import Path
from urllib.parse import urlparse

from openpyxl import load_workbook


SUPPORTED_PROVIDERS = {
    "ashby": "ashbyhq.com",
    "greenhouse": "greenhouse.io",
    "lever": "lever.co",
    "smartrecruiters": "smartrecruiters.com",
}
OUTPUT_FIELDS = [
    "company_name",
    "website_domain",
    "career_url",
    "ats_provider",
    "board_identifier",
    "india_hiring",
    "source_last_verified",
]


def build_seed(input_path: Path, output_path: Path) -> dict[str, int]:
    workbook = load_workbook(input_path, read_only=True, data_only=True)
    sheet = workbook["Companies"]
    rows = sheet.iter_rows(values_only=True)
    headers = next(rows)
    indexes = {str(value): index for index, value in enumerate(headers)}
    required = {
        "Company_Name",
        "Website_Domain",
        "Official_Careers_URL",
        "ATS_Provider",
        "ATS_Board_ID",
        "India_Hiring",
        "Last_Verified",
        "Verification_Status",
    }
    missing = sorted(required - indexes.keys())
    if missing:
        raise ValueError(f"Workbook is missing required columns: {', '.join(missing)}")

    selected: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    seen_boards: set[tuple[str, str]] = set()
    rejected = 0
    for row in rows:
        company = str(row[indexes["Company_Name"]] or "").strip()
        website = str(row[indexes["Website_Domain"]] or "").strip()
        career_url = str(row[indexes["Official_Careers_URL"]] or "").strip()
        provider = str(row[indexes["ATS_Provider"]] or "").strip().casefold()
        board = str(row[indexes["ATS_Board_ID"]] or "").strip()
        india_hiring = str(row[indexes["India_Hiring"]] or "Unknown").strip()
        last_verified = str(row[indexes["Last_Verified"]] or "").strip()
        status = str(row[indexes["Verification_Status"]] or "").strip().casefold()
        parsed = urlparse(career_url)
        host = (parsed.hostname or "").casefold()
        url_key = career_url.rstrip("/").casefold()
        board_key = (provider, board.casefold())
        if (
            not company
            or provider not in SUPPORTED_PROVIDERS
            or status != "ats_url_verified"
            or not board
            or parsed.scheme != "https"
            or SUPPORTED_PROVIDERS[provider] not in host
            or url_key in seen_urls
            or board_key in seen_boards
        ):
            rejected += 1
            continue
        seen_urls.add(url_key)
        seen_boards.add(board_key)
        selected.append({
            "company_name": company,
            "website_domain": website,
            "career_url": career_url.rstrip("/"),
            "ats_provider": provider,
            "board_identifier": board,
            "india_hiring": india_hiring,
            "source_last_verified": last_verified,
        })

    selected.sort(key=lambda item: (item["ats_provider"], item["company_name"].casefold()))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        writer.writerows(selected)
    return {"selected": len(selected), "rejected": rejected}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a validated public ATS source seed from the research workbook.")
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "app" / "data" / "company_sources_seed.csv",
    )
    args = parser.parse_args()
    stats = build_seed(args.input, args.output)
    print(f"Wrote {stats['selected']} supported sources to {args.output}; rejected {stats['rejected']} rows.")


if __name__ == "__main__":
    main()
