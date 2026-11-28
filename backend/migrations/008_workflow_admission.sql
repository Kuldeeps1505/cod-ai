CREATE TABLE workflow_replays (
    owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scope TEXT NOT NULL,
    request_key TEXT NOT NULL,
    signature TEXT NOT NULL,
    response_json TEXT,
    PRIMARY KEY (owner_id, scope, request_key)
);
ALTER TABLE conversation_messages ADD COLUMN job_id TEXT REFERENCES generation_jobs(id);
ALTER TABLE conversation_messages ADD COLUMN result_json TEXT;
ALTER TABLE design_assets ADD COLUMN title TEXT;
ALTER TABLE design_assets ADD COLUMN archived_at TEXT;
ALTER TABLE conversations ADD COLUMN project_id TEXT REFERENCES projects(id) ON DELETE SET NULL;
