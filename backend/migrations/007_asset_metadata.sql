ALTER TABLE design_assets ADD COLUMN width INTEGER CHECK(width > 0);
ALTER TABLE design_assets ADD COLUMN height INTEGER CHECK(height > 0);
CREATE INDEX design_assets_owner_created_idx ON design_assets(owner_id, created_at, id);
CREATE INDEX generation_jobs_owner_created_idx ON generation_jobs(owner_id, created_at, id);
CREATE TABLE ai_usage_records (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES generation_jobs(id) ON DELETE CASCADE,
    operation TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    parameters_json TEXT NOT NULL,
    duration_ms INTEGER NOT NULL CHECK(duration_ms >= 0),
    outcome TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX ai_usage_job_idx ON ai_usage_records(job_id);
