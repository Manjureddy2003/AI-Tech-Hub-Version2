from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    Uuid,
    create_engine,
    func,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, insert as pg_insert
from sqlalchemy.engine import Engine, RowMapping
from sqlalchemy.exc import SQLAlchemyError

from backend.app.core.config import Settings

logger = logging.getLogger(__name__)

metadata = MetaData()


resume_uploads = Table(
    "job_agent_resume_uploads",
    metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("original_filename", Text, nullable=False),
    Column("file_ext", Text, nullable=False),
    Column("file_size_bytes", Integer, nullable=False),
    Column("content_sha256", Text, nullable=False),
    Column("storage_bucket", Text, nullable=True),
    Column("storage_path", Text, nullable=True),
    Column("extracted_text", Text, nullable=True),
    Column("analysis_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_job_agent_resume_uploads_user_id", "user_id"),
)


candidate_profiles = Table(
    "job_agent_candidate_profiles",
    metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("resume_upload_id", Uuid(as_uuid=False), ForeignKey("job_agent_resume_uploads.id", ondelete="SET NULL"), nullable=True),
    Column("candidate_name", Text, nullable=True, server_default=text("''")),
    Column("target_role", Text, nullable=True, server_default=text("''")),
    Column("location", Text, nullable=True, server_default=text("''")),
    Column("parsed_resume_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("resume_analysis_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("skills", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("recommended_roles", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("resume_score", Integer, nullable=True, server_default=text("0")),
    Column("is_active", Boolean, nullable=False, server_default=text("true")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_job_agent_candidate_profiles_user_id", "user_id"),
    Index("ix_job_agent_candidate_profiles_user_id_is_active", "user_id", "is_active"),
)


job_fit_reports = Table(
    "job_agent_job_fit_reports",
    metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("candidate_profile_id", Uuid(as_uuid=False), ForeignKey("job_agent_candidate_profiles.id", ondelete="SET NULL"), nullable=True),
    Column("resume_upload_id", Uuid(as_uuid=False), ForeignKey("job_agent_resume_uploads.id", ondelete="SET NULL"), nullable=True),
    Column("company", Text, nullable=True, server_default=text("''")),
    Column("role_title", Text, nullable=True, server_default=text("''")),
    Column("job_url", Text, nullable=True, server_default=text("''")),
    Column("location", Text, nullable=True, server_default=text("''")),
    Column("job_description", Text, nullable=True, server_default=text("''")),
    Column("request_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("response_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("fit_score", Integer, nullable=True, server_default=text("0")),
    Column("readiness_score", Integer, nullable=True, server_default=text("0")),
    Column("risk_score", Integer, nullable=True, server_default=text("0")),
    Column("decision_label", Text, nullable=True, server_default=text("'Maybe'")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_job_agent_job_fit_reports_user_id", "user_id"),
)


tracker_rows = Table(
    "job_agent_tracker_rows",
    metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("job_fit_report_id", Uuid(as_uuid=False), ForeignKey("job_agent_job_fit_reports.id", ondelete="SET NULL"), nullable=True),
    Column("company_name", Text, nullable=False),
    Column("job_title", Text, nullable=False),
    Column("job_link", Text, nullable=False),
    Column("location", Text, nullable=True, server_default=text("''")),
    Column("source", Text, nullable=True, server_default=text("''")),
    Column("application_status", Text, nullable=False, server_default=text("'Ready for manual apply'")),
    Column("applied", Boolean, nullable=False, server_default=text("false")),
    Column("selected", Boolean, nullable=False, server_default=text("true")),
    Column("notes", Text, nullable=True, server_default=text("''")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_job_agent_tracker_rows_user_id", "user_id"),
    Index("ix_job_agent_tracker_rows_user_id_application_status", "user_id", "application_status"),
)


generated_files = Table(
    "job_agent_generated_files",
    metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("candidate_profile_id", Uuid(as_uuid=False), ForeignKey("job_agent_candidate_profiles.id", ondelete="SET NULL"), nullable=True),
    Column("job_fit_report_id", Uuid(as_uuid=False), ForeignKey("job_agent_job_fit_reports.id", ondelete="SET NULL"), nullable=True),
    Column("file_kind", Text, nullable=False),
    Column("filename", Text, nullable=False),
    Column("media_type", Text, nullable=False),
    Column("storage_bucket", Text, nullable=False),
    Column("storage_path", Text, nullable=False),
    Column("size_bytes", Integer, nullable=False, server_default=text("0")),
    Column("request_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("metadata_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_job_agent_generated_files_user_id", "user_id"),
    Index("ix_job_agent_generated_files_user_id_created_at", "user_id", "created_at"),
)


workflow_states = Table(
    "job_agent_workflow_states",
    metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("resume_upload_id", Uuid(as_uuid=False), ForeignKey("job_agent_resume_uploads.id", ondelete="SET NULL"), nullable=True),
    Column("candidate_profile_id", Uuid(as_uuid=False), ForeignKey("job_agent_candidate_profiles.id", ondelete="SET NULL"), nullable=True),
    Column("stage", Text, nullable=False, server_default=text("'upload'")),
    Column("workflow_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_job_agent_workflow_states_user_id", "user_id"),
    Index("ix_job_agent_workflow_states_user_id_updated_at", "user_id", "updated_at"),
)

company_sources = Table(
    "job_agent_company_sources",
    metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column("company_name", Text, nullable=False),
    Column("company_domain", Text, nullable=True, server_default=text("''")),
    Column("career_url", Text, nullable=False),
    Column("ats_provider", Text, nullable=False, server_default=text("'custom'")),
    Column("board_identifier", Text, nullable=True, server_default=text("''")),
    Column("discovered_from", Text, nullable=True, server_default=text("''")),
    Column("verification_status", Text, nullable=False, server_default=text("'verification_pending'")),
    Column("confidence", Integer, nullable=False, server_default=text("0")),
    Column("enabled", Boolean, nullable=False, server_default=text("true")),
    Column("failure_count", Integer, nullable=False, server_default=text("0")),
    Column("metadata_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("first_discovered_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("last_checked_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("last_successful_fetch_at", DateTime(timezone=True), nullable=True),
    Index("ux_job_agent_company_source", "ats_provider", "career_url", unique=True),
    Index("ix_job_agent_company_sources_enabled", "enabled"),
)


job_postings = Table(
    "job_agent_job_postings",
    metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column("company_source_id", Uuid(as_uuid=False), ForeignKey("job_agent_company_sources.id", ondelete="SET NULL"), nullable=True),
    Column("source_job_id", Text, nullable=True, server_default=text("''")),
    Column("requisition_id", Text, nullable=True, server_default=text("''")),
    Column("company_name", Text, nullable=False),
    Column("company_domain", Text, nullable=True, server_default=text("''")),
    Column("title", Text, nullable=False),
    Column("normalized_title", Text, nullable=False),
    Column("location", Text, nullable=True, server_default=text("''")),
    Column("work_mode", Text, nullable=False, server_default=text("'unknown'")),
    Column("employment_type", Text, nullable=True, server_default=text("''")),
    Column("description", Text, nullable=False),
    Column("apply_url", Text, nullable=False),
    Column("career_page_url", Text, nullable=True, server_default=text("''")),
    Column("ats_provider", Text, nullable=False, server_default=text("'custom'")),
    Column("published_at", DateTime(timezone=True), nullable=True),
    Column("valid_through", DateTime(timezone=True), nullable=True),
    Column("last_verified_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("verification_status", Text, nullable=False),
    Column("source_confidence", Integer, nullable=False, server_default=text("0")),
    Column("is_active", Boolean, nullable=False, server_default=text("true")),
    Column("normalized_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("matching_metadata_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("first_discovered_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("last_observed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ux_job_agent_posting_apply_url", "apply_url", unique=True),
    Index("ix_job_agent_postings_active_title", "is_active", "normalized_title"),
    Index("ix_job_agent_postings_company_source", "company_source_id"),
)


daily_job_deliveries = Table(
    "job_agent_daily_job_deliveries",
    metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("delivered_on", Date, nullable=False),
    Column("job_url", Text, nullable=False),
    Column("job_snapshot_json", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ux_job_agent_daily_delivery", "user_id", "delivered_on", "job_url", unique=True),
    Index("ix_job_agent_daily_delivery_user_date", "user_id", "delivered_on"),
)


class JobAgentRepository:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.database_url = _normalize_database_url(settings.job_agent_database_url)
        self.enabled = bool(settings.job_agent_persistence_enabled and self.database_url)
        self._engine: Engine | None = None

    @property
    def engine(self) -> Engine:
        if not self.enabled or not self.database_url:
            raise RuntimeError("AI Job Agent persistence is not configured.")
        if self._engine is None:
            self._engine = create_engine(self.database_url, pool_pre_ping=True, future=True)
            metadata.create_all(self._engine)
        return self._engine

    def healthcheck(self) -> bool:
        if not self.enabled:
            return False
        with self.engine.connect() as connection:
            connection.execute(select(1))
        return True

    def create_resume_upload(
        self,
        user_id: int,
        filename: str,
        content: bytes,
        extracted_text: str,
        analysis: Any,
        storage_bucket: str | None = None,
        storage_path: str | None = None,
    ) -> dict[str, Any]:
        upload_id = str(uuid.uuid4())
        values = {
            "id": upload_id,
            "user_id": user_id,
            "original_filename": filename,
            "file_ext": Path(filename).suffix.lower(),
            "file_size_bytes": len(content),
            "content_sha256": hashlib.sha256(content).hexdigest(),
            "storage_bucket": storage_bucket,
            "storage_path": storage_path,
            "extracted_text": extracted_text,
            "analysis_json": _jsonable(analysis),
        }
        with self.engine.begin() as connection:
            row = connection.execute(
                resume_uploads.insert().values(**values).returning(resume_uploads)
            ).mappings().one()
        return _row_to_dict(row)

    def upsert_candidate_profile(
        self,
        user_id: int,
        resume_upload_id: str | None,
        parsed_resume: Any,
        analysis: Any,
    ) -> dict[str, Any]:
        parsed = _jsonable(parsed_resume)
        analysis_json = _jsonable(analysis)
        candidate_name = _first_text(parsed.get("name"), analysis_json.get("name"))
        recommended_roles = _list_value(analysis_json.get("recommended_roles"))
        target_role = _first_text(parsed.get("title"), analysis_json.get("current_role"), recommended_roles[0] if recommended_roles else "")
        skills = _dedupe_list([*_list_value(parsed.get("skills")), *_list_value(analysis_json.get("skills"))])

        with self.engine.begin() as connection:
            owned_resume_upload_id = self._owned_id(connection, resume_uploads, user_id, resume_upload_id)
            existing = connection.execute(
                select(candidate_profiles)
                .where(candidate_profiles.c.user_id == user_id, candidate_profiles.c.is_active.is_(True))
                .order_by(candidate_profiles.c.updated_at.desc(), candidate_profiles.c.created_at.desc())
                .limit(1)
            ).mappings().first()

            values = {
                "resume_upload_id": owned_resume_upload_id,
                "candidate_name": candidate_name,
                "target_role": target_role,
                "location": _first_text(parsed.get("location")),
                "parsed_resume_json": parsed,
                "resume_analysis_json": analysis_json,
                "skills": skills,
                "recommended_roles": recommended_roles,
                "resume_score": int(analysis_json.get("resume_score") or 0),
                "is_active": True,
                "updated_at": func.now(),
            }
            if existing:
                row = connection.execute(
                    candidate_profiles.update()
                    .where(candidate_profiles.c.id == existing["id"], candidate_profiles.c.user_id == user_id)
                    .values(**values)
                    .returning(candidate_profiles)
                ).mappings().one()
            else:
                row = connection.execute(
                    candidate_profiles.insert()
                    .values(id=str(uuid.uuid4()), user_id=user_id, **values)
                    .returning(candidate_profiles)
                ).mappings().one()
        return _row_to_dict(row)

    def create_job_fit_report(
        self,
        user_id: int,
        payload: Any,
        response: Any,
        candidate_profile_id: str | None = None,
        resume_upload_id: str | None = None,
    ) -> dict[str, Any]:
        request_json = _jsonable(payload)
        response_json = _jsonable(response)
        with self.engine.begin() as connection:
            owned_candidate_profile_id = self._owned_id(connection, candidate_profiles, user_id, candidate_profile_id)
            owned_resume_upload_id = self._owned_id(connection, resume_uploads, user_id, resume_upload_id)
            row = connection.execute(
                job_fit_reports.insert()
                .values(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    candidate_profile_id=owned_candidate_profile_id,
                    resume_upload_id=owned_resume_upload_id,
                    company=response_json.get("company") or "",
                    role_title=response_json.get("role_title") or "",
                    job_url=request_json.get("job_url") or "",
                    location=response_json.get("location") or request_json.get("location") or "",
                    job_description=request_json.get("job_description") or "",
                    request_json=request_json,
                    response_json=response_json,
                    fit_score=int(response_json.get("fit_score") or 0),
                    readiness_score=int(response_json.get("readiness_score") or 0),
                    risk_score=int(response_json.get("risk_score") or 0),
                    decision_label=response_json.get("decision_label") or "Maybe",
                )
                .returning(job_fit_reports)
            ).mappings().one()
        return _row_to_dict(row)

    def upsert_tracker_rows(self, user_id: int, rows: list[Any], job_fit_report_id: str | None = None) -> list[dict[str, Any]]:
        saved_rows: list[dict[str, Any]] = []
        with self.engine.begin() as connection:
            owned_job_fit_report_id = self._owned_id(connection, job_fit_reports, user_id, job_fit_report_id)
            for row_data in rows:
                row_json = _jsonable(row_data)
                company_name = _first_text(row_json.get("company_name"), row_json.get("company"))
                job_title = _first_text(row_json.get("job_title"), row_json.get("title"))
                job_link = _first_text(row_json.get("job_link"), row_json.get("url"))
                if not company_name or not job_title or not job_link:
                    continue

                values = {
                    "job_fit_report_id": owned_job_fit_report_id,
                    "company_name": company_name,
                    "job_title": job_title,
                    "job_link": job_link,
                    "location": _first_text(row_json.get("location")),
                    "source": _first_text(row_json.get("source")),
                    "application_status": _first_text(row_json.get("application_status")) or "Ready for manual apply",
                    "applied": bool(row_json.get("applied")),
                    "selected": bool(row_json.get("selected", True)),
                    "notes": _first_text(row_json.get("notes")),
                    "updated_at": func.now(),
                }
                existing = connection.execute(
                    select(tracker_rows)
                    .where(
                        tracker_rows.c.user_id == user_id,
                        tracker_rows.c.company_name == company_name,
                        tracker_rows.c.job_title == job_title,
                        tracker_rows.c.job_link == job_link,
                    )
                    .limit(1)
                ).mappings().first()
                if existing:
                    # Search-result refreshes must never erase a status that the
                    # user explicitly set in the application tracker.
                    if bool(existing["applied"]):
                        values["applied"] = True
                        values["application_status"] = existing["application_status"] or "Applied"
                    saved = connection.execute(
                        tracker_rows.update()
                        .where(tracker_rows.c.id == existing["id"], tracker_rows.c.user_id == user_id)
                        .values(**values)
                        .returning(tracker_rows)
                    ).mappings().one()
                else:
                    saved = connection.execute(
                        tracker_rows.insert()
                        .values(id=str(uuid.uuid4()), user_id=user_id, **values)
                        .returning(tracker_rows)
                    ).mappings().one()
                saved_rows.append(_row_to_dict(saved))
        return saved_rows

    def upsert_discovered_jobs(self, user_id: int, jobs: list[Any]) -> list[dict[str, Any]]:
        saved_jobs: list[dict[str, Any]] = []
        with self.engine.begin() as connection:
            for raw_job in jobs:
                job = _jsonable(raw_job)
                if job.get("verification_status") not in {"verified_active", "recently_active"}:
                    continue
                company_name = _first_text(job.get("company_name"), job.get("company"))
                apply_url = _first_text(job.get("apply_url"), job.get("url"))
                title = _first_text(job.get("title"))
                career_url = _first_text(job.get("career_page_url"), apply_url)
                provider = _first_text(job.get("ats_provider")) or "custom"
                if not company_name or not apply_url or not title:
                    continue

                source_row = connection.execute(
                    select(company_sources).where(
                        company_sources.c.ats_provider == provider,
                        company_sources.c.career_url == career_url,
                    ).limit(1)
                ).mappings().first()
                source_values = {
                    "company_name": company_name,
                    "company_domain": _first_text(job.get("company_domain")),
                    "career_url": career_url,
                    "ats_provider": provider,
                    "board_identifier": _board_identifier(career_url, provider),
                    "discovered_from": apply_url,
                    "verification_status": "verified_active",
                    "confidence": int(float(job.get("source_confidence") or 0.9) * 100),
                    "enabled": True,
                    "failure_count": 0,
                    "last_checked_at": func.now(),
                    "last_successful_fetch_at": func.now(),
                    "metadata_json": {"discovered_automatically": True},
                }
                if source_row:
                    saved_source = connection.execute(
                        company_sources.update()
                        .where(company_sources.c.id == source_row["id"])
                        .values(**source_values)
                        .returning(company_sources)
                    ).mappings().one()
                else:
                    saved_source = connection.execute(
                        company_sources.insert()
                        .values(id=str(uuid.uuid4()), **source_values)
                        .returning(company_sources)
                    ).mappings().one()

                normalized = {
                    **job,
                    "company_source_id": str(saved_source["id"]),
                    "company_name": company_name,
                    "title": title,
                    "apply_url": apply_url,
                }
                values = {
                    "company_source_id": saved_source["id"],
                    "source_job_id": _first_text(job.get("source_job_id")),
                    "requisition_id": _first_text(job.get("requisition_id")),
                    "company_name": company_name,
                    "company_domain": _first_text(job.get("company_domain")),
                    "title": title,
                    "normalized_title": title.casefold(),
                    "location": _first_text(job.get("location")),
                    "work_mode": _first_text(job.get("work_mode")) or "unknown",
                    "employment_type": _first_text(job.get("employment_type")),
                    "description": _first_text(job.get("description")),
                    "apply_url": apply_url,
                    "career_page_url": career_url,
                    "ats_provider": provider,
                    "last_verified_at": func.now(),
                    "verification_status": job.get("verification_status") or "verified_active",
                    "source_confidence": int(float(job.get("source_confidence") or 0.9) * 100),
                    "is_active": True,
                    "normalized_json": normalized,
                    "matching_metadata_json": {
                        "user_id": user_id,
                        "score": int(job.get("resume_match_score") or 0),
                        "breakdown": job.get("match_breakdown") or {},
                        "evidence": job.get("match_evidence") or [],
                    },
                    "last_observed_at": func.now(),
                }
                existing = connection.execute(
                    select(job_postings.c.id).where(job_postings.c.apply_url == apply_url).limit(1)
                ).mappings().first()
                if existing:
                    saved = connection.execute(
                        job_postings.update().where(job_postings.c.id == existing["id"]).values(**values).returning(job_postings)
                    ).mappings().one()
                else:
                    saved = connection.execute(
                        job_postings.insert().values(id=str(uuid.uuid4()), **values).returning(job_postings)
                    ).mappings().one()
                saved_jobs.append(_row_to_dict(saved))
        return saved_jobs

    def upsert_company_sources(self, sources: list[Any], batch_size: int = 500) -> int:
        """Idempotently seed validated official ATS boards without resetting refresh state."""
        values: list[dict[str, Any]] = []
        for raw_source in sources:
            source = _jsonable(raw_source)
            career_url = _first_text(source.get("career_url")).rstrip("/")
            provider = _first_text(source.get("ats_provider")).casefold()
            board_identifier = _first_text(source.get("board_identifier"))
            company_name = _first_text(source.get("company_name"))
            if not career_url or not provider or not board_identifier or not company_name:
                continue
            values.append({
                "id": str(uuid.uuid4()),
                "company_name": company_name,
                "company_domain": _first_text(source.get("company_domain")),
                "career_url": career_url,
                "ats_provider": provider,
                "board_identifier": board_identifier,
                "discovered_from": _first_text(source.get("discovered_from")) or "bundled_company_source_catalog",
                "verification_status": "verification_pending",
                "confidence": int(float(source.get("confidence") or 0.9) * 100),
                "enabled": True,
                "failure_count": 0,
                "metadata_json": source.get("metadata_json") or {},
            })

        with self.engine.begin() as connection:
            for offset in range(0, len(values), max(1, batch_size)):
                batch = values[offset:offset + max(1, batch_size)]
                statement = pg_insert(company_sources).values(batch)
                statement = statement.on_conflict_do_update(
                    index_elements=[company_sources.c.ats_provider, company_sources.c.career_url],
                    set_={
                        "company_name": statement.excluded.company_name,
                        "company_domain": statement.excluded.company_domain,
                        "board_identifier": statement.excluded.board_identifier,
                        "discovered_from": statement.excluded.discovered_from,
                        "confidence": statement.excluded.confidence,
                        "metadata_json": statement.excluded.metadata_json,
                    },
                )
                connection.execute(statement)
        return len(values)

    def company_source_stats(self) -> dict[str, int]:
        with self.engine.connect() as connection:
            rows = connection.execute(
                select(company_sources.c.verification_status, func.count())
                .group_by(company_sources.c.verification_status)
            ).all()
            total = connection.execute(select(func.count()).select_from(company_sources)).scalar_one()
            enabled = connection.execute(
                select(func.count()).select_from(company_sources).where(company_sources.c.enabled.is_(True))
            ).scalar_one()
        stats = {f"status_{str(status or 'unknown')}": int(count) for status, count in rows}
        return {"total_sources": int(total), "enabled_sources": int(enabled), **stats}

    def list_due_company_sources(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.engine.begin() as connection:
            rows = connection.execute(
                select(company_sources)
                .where(
                    company_sources.c.enabled.is_(True),
                    company_sources.c.ats_provider.in_(["greenhouse", "lever", "ashby", "smartrecruiters"]),
                )
                .order_by(company_sources.c.last_checked_at.asc())
                .limit(limit)
                .with_for_update(skip_locked=True)
            ).mappings().all()
            source_ids = [row["id"] for row in rows]
            if source_ids:
                # Claim the batch immediately so concurrent searches/workers do
                # not spend external requests refreshing the same boards.
                connection.execute(
                    company_sources.update()
                    .where(company_sources.c.id.in_(source_ids))
                    .values(last_checked_at=func.now())
                )
        return [_row_to_dict(row) for row in rows]

    def search_verified_jobs(
        self,
        role: str,
        location: str = "",
        stale_hours: int = 12,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max(stale_hours, 1))
        with self.engine.connect() as connection:
            rows = connection.execute(
                select(job_postings.c.normalized_json)
                .where(
                    job_postings.c.is_active.is_(True),
                    job_postings.c.verification_status.in_(["verified_active", "recently_active"]),
                    job_postings.c.last_verified_at >= cutoff,
                )
                .order_by(job_postings.c.last_verified_at.desc())
                .limit(max(limit * 5, 50))
            ).scalars().all()
        role_tokens = {token for token in role.casefold().split() if len(token) > 2}
        location_tokens = {token for token in location.casefold().replace("bangalore", "bengaluru").split() if len(token) > 2}
        matches = []
        for raw in rows:
            job = dict(raw or {})
            title_tokens = set(str(job.get("title") or "").casefold().split())
            job_location = str(job.get("location") or "").casefold().replace("bangalore", "bengaluru")
            if role_tokens and len(role_tokens & title_tokens) / len(role_tokens) < 0.4:
                continue
            if location_tokens and "remote" not in job_location and not any(token in job_location for token in location_tokens):
                continue
            matches.append(job)
            if len(matches) >= limit:
                break
        return matches

    def allocate_daily_jobs(
        self,
        user_id: int,
        jobs: list[Any],
        daily_limit: int = 10,
    ) -> tuple[list[dict[str, Any]], int]:
        today = datetime.now(timezone.utc).date()
        with self.engine.begin() as connection:
            existing_rows = connection.execute(
                select(daily_job_deliveries)
                .where(
                    daily_job_deliveries.c.user_id == user_id,
                    daily_job_deliveries.c.delivered_on == today,
                )
                .order_by(daily_job_deliveries.c.created_at.asc())
            ).mappings().all()
            applied_urls = set(
                connection.execute(
                    select(tracker_rows.c.job_link).where(
                        tracker_rows.c.user_id == user_id,
                        tracker_rows.c.applied.is_(True),
                    )
                ).scalars().all()
            )
            current_jobs = [_jsonable(raw_job) for raw_job in jobs]
            delivered_urls = {str(row["job_url"]) for row in existing_rows}
            selected: list[dict[str, Any]] = []
            selected_urls: set[str] = set()
            for job in current_jobs:
                job_url = _first_text(job.get("url"), job.get("apply_url"))
                if (
                    not job_url
                    or job_url in applied_urls
                    or job_url in selected_urls
                    or job.get("verification_status") not in {"verified_active", "recently_active"}
                ):
                    continue
                selected.append(job)
                selected_urls.add(job_url)
                if job_url not in delivered_urls:
                    connection.execute(
                        daily_job_deliveries.insert().values(
                            id=str(uuid.uuid4()),
                            user_id=user_id,
                            delivered_on=today,
                            job_url=job_url,
                            job_snapshot_json=job,
                        )
                    )
                    delivered_urls.add(job_url)
                if len(selected) >= daily_limit:
                    break
            # This field describes the current delivery, not a historical cap
            # that can shrink later searches after the user changes filters.
            delivered_today = len(selected)
        return selected[:daily_limit], delivered_today

    def reset_user_workflow(self, user_id: int) -> dict[str, int]:
        """Clear user-owned Job Agent session state while retaining generated artifacts."""
        with self.engine.begin() as connection:
            tracker_count = connection.execute(
                tracker_rows.delete().where(tracker_rows.c.user_id == user_id)
            ).rowcount or 0
            delivery_count = connection.execute(
                daily_job_deliveries.delete().where(daily_job_deliveries.c.user_id == user_id)
            ).rowcount or 0
            workflow_count = connection.execute(
                workflow_states.delete().where(workflow_states.c.user_id == user_id)
            ).rowcount or 0
            profile_count = connection.execute(
                candidate_profiles.update()
                .where(candidate_profiles.c.user_id == user_id, candidate_profiles.c.is_active.is_(True))
                .values(is_active=False, updated_at=func.now())
            ).rowcount or 0
        return {
            "tracker_rows_cleared": int(tracker_count),
            "deliveries_cleared": int(delivery_count),
            "workflows_cleared": int(workflow_count),
            "profiles_deactivated": int(profile_count),
        }

    def mark_job_applied(self, user_id: int, job_url: str) -> dict[str, Any] | None:
        with self.engine.begin() as connection:
            row = connection.execute(
                tracker_rows.update()
                .where(
                    tracker_rows.c.user_id == user_id,
                    tracker_rows.c.job_link == job_url,
                )
                .values(
                    applied=True,
                    application_status="Applied",
                    updated_at=func.now(),
                )
                .returning(tracker_rows)
            ).mappings().first()
        return _row_to_dict(row)

    def mark_source_refresh(
        self,
        source_id: str,
        success: bool,
        metadata_json: dict[str, Any] | None = None,
    ) -> None:
        with self.engine.begin() as connection:
            current = connection.execute(
                select(company_sources.c.failure_count, company_sources.c.metadata_json)
                .where(company_sources.c.id == source_id)
            ).mappings().first()
            failure_count = 0 if success else int((current or {}).get("failure_count") or 0) + 1
            merged_metadata = {**dict((current or {}).get("metadata_json") or {}), **(metadata_json or {})}
            connection.execute(
                company_sources.update()
                .where(company_sources.c.id == source_id)
                .values(
                    last_checked_at=func.now(),
                    last_successful_fetch_at=func.now() if success else company_sources.c.last_successful_fetch_at,
                    failure_count=failure_count,
                    enabled=failure_count < 5,
                    verification_status="verified_active" if success else "verification_failed",
                    metadata_json=merged_metadata,
                )
            )

    def create_generated_file(
        self,
        user_id: int,
        file_kind: str,
        filename: str,
        media_type: str,
        bytes_or_size: bytes | int,
        storage_path: str,
        metadata: dict[str, Any],
        candidate_profile_id: str | None = None,
        job_fit_report_id: str | None = None,
        storage_bucket: str | None = None,
        request_json: Any | None = None,
    ) -> dict[str, Any]:
        size_bytes = len(bytes_or_size) if isinstance(bytes_or_size, bytes) else int(bytes_or_size or 0)
        with self.engine.begin() as connection:
            owned_candidate_profile_id = self._owned_id(connection, candidate_profiles, user_id, candidate_profile_id)
            owned_job_fit_report_id = self._owned_id(connection, job_fit_reports, user_id, job_fit_report_id)
            row = connection.execute(
                generated_files.insert()
                .values(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    candidate_profile_id=owned_candidate_profile_id,
                    job_fit_report_id=owned_job_fit_report_id,
                    file_kind=file_kind,
                    filename=filename,
                    media_type=media_type,
                    storage_bucket=storage_bucket or self.settings.job_agent_storage_bucket,
                    storage_path=storage_path,
                    size_bytes=size_bytes,
                    request_json=_jsonable(request_json or {}),
                    metadata_json=_jsonable(metadata or {}),
                )
                .returning(generated_files)
            ).mappings().one()
        return _row_to_dict(row)

    def save_workflow_state(
        self,
        user_id: int,
        workflow_id: str | None,
        stage: str,
        workflow: Any,
        resume_upload_id: str | None = None,
        candidate_profile_id: str | None = None,
    ) -> dict[str, Any]:
        clean_workflow_id = _clean_uuid(workflow_id) or str(uuid.uuid4())
        with self.engine.begin() as connection:
            owned_resume_upload_id = self._owned_id(connection, resume_uploads, user_id, resume_upload_id)
            owned_candidate_profile_id = self._owned_id(connection, candidate_profiles, user_id, candidate_profile_id)
            existing = connection.execute(
                select(workflow_states.c.id).where(
                    workflow_states.c.id == clean_workflow_id,
                    workflow_states.c.user_id == user_id,
                )
            ).scalar_one_or_none()
            values = {
                "resume_upload_id": owned_resume_upload_id,
                "candidate_profile_id": owned_candidate_profile_id,
                "stage": stage,
                "workflow_json": _jsonable(workflow),
                "updated_at": func.now(),
            }
            if existing:
                row = connection.execute(
                    workflow_states.update()
                    .where(workflow_states.c.id == clean_workflow_id, workflow_states.c.user_id == user_id)
                    .values(**values)
                    .returning(workflow_states)
                ).mappings().one()
            else:
                row = connection.execute(
                    workflow_states.insert()
                    .values(id=clean_workflow_id, user_id=user_id, **values)
                    .returning(workflow_states)
                ).mappings().one()
        return _row_to_dict(row)

    def get_latest_workflow(self, user_id: int) -> dict[str, Any] | None:
        with self.engine.connect() as connection:
            row = connection.execute(
                select(workflow_states)
                .where(workflow_states.c.user_id == user_id)
                .order_by(workflow_states.c.updated_at.desc())
                .limit(1)
            ).mappings().first()
        return _row_to_dict(row)

    def get_latest_state(self, user_id: int) -> dict[str, Any]:
        with self.engine.connect() as connection:
            candidate_profile = connection.execute(
                select(candidate_profiles)
                .where(candidate_profiles.c.user_id == user_id, candidate_profiles.c.is_active.is_(True))
                .order_by(candidate_profiles.c.updated_at.desc(), candidate_profiles.c.created_at.desc())
                .limit(1)
            ).mappings().first()
            latest_resume_upload = None
            if candidate_profile and candidate_profile.get("resume_upload_id"):
                latest_resume_upload = connection.execute(
                    select(resume_uploads)
                    .where(resume_uploads.c.user_id == user_id, resume_uploads.c.id == candidate_profile["resume_upload_id"])
                    .limit(1)
                ).mappings().first()
            if latest_resume_upload is None:
                latest_resume_upload = connection.execute(
                    select(resume_uploads)
                    .where(resume_uploads.c.user_id == user_id)
                    .order_by(resume_uploads.c.created_at.desc())
                    .limit(1)
                ).mappings().first()
            latest_job_fit = connection.execute(
                select(job_fit_reports)
                .where(job_fit_reports.c.user_id == user_id)
                .order_by(job_fit_reports.c.created_at.desc())
                .limit(1)
            ).mappings().first()

        return {
            "candidate_profile": _row_to_dict(candidate_profile),
            "latest_resume_upload": _row_to_dict(latest_resume_upload),
            "latest_job_fit": _row_to_dict(latest_job_fit),
            "tracker_rows": self.list_tracker_rows(user_id),
            "generated_files": self.list_generated_files(user_id),
            "workflow": self.get_latest_workflow(user_id),
        }

    def list_tracker_rows(self, user_id: int) -> list[dict[str, Any]]:
        with self.engine.connect() as connection:
            rows = connection.execute(
                select(tracker_rows)
                .where(tracker_rows.c.user_id == user_id)
                .order_by(tracker_rows.c.updated_at.desc(), tracker_rows.c.created_at.desc())
            ).mappings().all()
        return [_row_to_dict(row) for row in rows]

    def update_tracker_row(
        self,
        user_id: int,
        row_id: str,
        application_status: str | None = None,
        applied: bool | None = None,
        notes: str | None = None,
    ) -> dict[str, Any] | None:
        values: dict[str, Any] = {"updated_at": func.now()}
        if application_status is not None:
            values["application_status"] = application_status
        if applied is not None:
            values["applied"] = applied
        if notes is not None:
            values["notes"] = notes
        if len(values) == 1:
            return None

        with self.engine.begin() as connection:
            row = connection.execute(
                update(tracker_rows)
                .where(tracker_rows.c.id == row_id, tracker_rows.c.user_id == user_id)
                .values(**values)
                .returning(tracker_rows)
            ).mappings().first()
        return _row_to_dict(row)

    def list_generated_files(self, user_id: int) -> list[dict[str, Any]]:
        with self.engine.connect() as connection:
            rows = connection.execute(
                select(generated_files)
                .where(generated_files.c.user_id == user_id)
                .order_by(generated_files.c.created_at.desc())
                .limit(50)
            ).mappings().all()
        return [_row_to_dict(row) for row in rows]

    def _owned_id(self, connection: Any, table: Table, user_id: int, value: str | None) -> str | None:
        clean = _clean_uuid(value)
        if not clean:
            return None
        exists = connection.execute(
            select(table.c.id).where(table.c.id == clean, table.c.user_id == user_id).limit(1)
        ).scalar_one_or_none()
        return str(exists) if exists else None


def get_job_agent_repository(settings: Settings) -> JobAgentRepository:
    return JobAgentRepository(settings)


def persistence_unavailable(exc: Exception) -> bool:
    return isinstance(exc, (SQLAlchemyError, RuntimeError))


def _normalize_database_url(value: str | None) -> str | None:
    if not value:
        return None
    clean = value.strip()
    if clean.startswith("postgres://"):
        return f"postgresql://{clean[len('postgres://'):]}"
    return clean


def _jsonable(value: Any) -> Any:
    if value is None:
        return {}
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _row_to_dict(row: RowMapping | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    for key, value in list(data.items()):
        if hasattr(value, "isoformat"):
            data[key] = value.isoformat()
        elif isinstance(value, uuid.UUID):
            data[key] = str(value)
    return data


def _clean_uuid(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(uuid.UUID(str(value)))
    except (TypeError, ValueError):
        return None


def _first_text(*values: Any) -> str:
    for value in values:
        text_value = str(value or "").strip()
        if text_value:
            return text_value
    return ""


def _list_value(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item or "").strip()]


def _dedupe_list(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        clean = value.strip()
        key = clean.casefold()
        if not clean or key in seen:
            continue
        seen.add(key)
        result.append(clean)
    return result


def _board_identifier(career_url: str, provider: str) -> str:
    from urllib.parse import urlparse

    parts = [part for part in urlparse(career_url).path.split("/") if part]
    if provider in {"greenhouse", "lever", "ashby", "smartrecruiters"} and parts:
        return parts[0]
    return ""
