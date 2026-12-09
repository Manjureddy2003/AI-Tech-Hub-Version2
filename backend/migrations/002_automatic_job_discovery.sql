CREATE TABLE IF NOT EXISTS job_agent_company_sources (
    id UUID PRIMARY KEY,
    company_name TEXT NOT NULL,
    company_domain TEXT NOT NULL DEFAULT '',
    career_url TEXT NOT NULL,
    ats_provider TEXT NOT NULL DEFAULT 'custom',
    board_identifier TEXT NOT NULL DEFAULT '',
    discovered_from TEXT NOT NULL DEFAULT '',
    verification_status TEXT NOT NULL DEFAULT 'verification_pending',
    confidence INTEGER NOT NULL DEFAULT 0,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    failure_count INTEGER NOT NULL DEFAULT 0,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    first_discovered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_successful_fetch_at TIMESTAMPTZ NULL,
    CONSTRAINT ux_job_agent_company_source UNIQUE (ats_provider, career_url)
);

CREATE INDEX IF NOT EXISTS ix_job_agent_company_sources_enabled
    ON job_agent_company_sources(enabled);

CREATE TABLE IF NOT EXISTS job_agent_job_postings (
    id UUID PRIMARY KEY,
    company_source_id UUID NULL REFERENCES job_agent_company_sources(id) ON DELETE SET NULL,
    source_job_id TEXT NOT NULL DEFAULT '',
    requisition_id TEXT NOT NULL DEFAULT '',
    company_name TEXT NOT NULL,
    company_domain TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    normalized_title TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    work_mode TEXT NOT NULL DEFAULT 'unknown',
    employment_type TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL,
    apply_url TEXT NOT NULL UNIQUE,
    career_page_url TEXT NOT NULL DEFAULT '',
    ats_provider TEXT NOT NULL DEFAULT 'custom',
    published_at TIMESTAMPTZ NULL,
    valid_through TIMESTAMPTZ NULL,
    last_verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    verification_status TEXT NOT NULL,
    source_confidence INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    normalized_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    matching_metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    first_discovered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_observed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_job_agent_postings_active_title
    ON job_agent_job_postings(is_active, normalized_title);
CREATE INDEX IF NOT EXISTS ix_job_agent_postings_company_source
    ON job_agent_job_postings(company_source_id);
