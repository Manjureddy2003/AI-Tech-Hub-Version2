CREATE TABLE IF NOT EXISTS job_agent_daily_job_deliveries (
    id UUID PRIMARY KEY,
    user_id INTEGER NOT NULL,
    delivered_on DATE NOT NULL,
    job_url TEXT NOT NULL,
    job_snapshot_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ux_job_agent_daily_delivery UNIQUE (user_id, delivered_on, job_url)
);

CREATE INDEX IF NOT EXISTS ix_job_agent_daily_delivery_user_date
    ON job_agent_daily_job_deliveries(user_id, delivered_on);
