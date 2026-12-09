-- Apply only when the deployment does not allow SQLAlchemy metadata.create_all
-- to create new tables automatically.
CREATE TABLE IF NOT EXISTS job_agent_workflow_states (
    id UUID PRIMARY KEY,
    user_id INTEGER NOT NULL,
    resume_upload_id UUID NULL REFERENCES job_agent_resume_uploads(id) ON DELETE SET NULL,
    candidate_profile_id UUID NULL REFERENCES job_agent_candidate_profiles(id) ON DELETE SET NULL,
    stage TEXT NOT NULL DEFAULT 'upload',
    workflow_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_job_agent_workflow_states_user_id
    ON job_agent_workflow_states(user_id);
CREATE INDEX IF NOT EXISTS ix_job_agent_workflow_states_user_id_updated_at
    ON job_agent_workflow_states(user_id, updated_at DESC);
