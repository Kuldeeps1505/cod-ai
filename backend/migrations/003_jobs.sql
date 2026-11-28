CREATE TABLE queue_guard (id INTEGER PRIMARY KEY);
INSERT INTO queue_guard VALUES (1);
CREATE TABLE generation_jobs (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('PENDING', 'QUEUED', 'PROCESSING', 'RETRYING', 'COMPLETED', 'FAILED', 'CANCELLED')),
    payload_json TEXT NOT NULL,
    result_json TEXT,
    idempotency_key TEXT,
    request_hash TEXT NOT NULL,
    request_id TEXT,
    attempt INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    available_at TEXT NOT NULL,
    lease_token TEXT,
    lease_until TEXT,
    last_dispatch TEXT,
    error_code TEXT,
    error_message TEXT,
    progress_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, idempotency_key)
);
CREATE INDEX jobs_owner_idx ON generation_jobs(owner_id, id);
CREATE INDEX jobs_dispatch_idx ON generation_jobs(state, available_at, last_dispatch);
CREATE INDEX jobs_lease_idx ON generation_jobs(state, lease_until);
CREATE TABLE job_attempts (
    job_id TEXT NOT NULL REFERENCES generation_jobs(id) ON DELETE CASCADE,
    attempt INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    error_code TEXT,
    PRIMARY KEY (job_id, attempt)
);
ALTER TABLE design_assets ADD COLUMN job_id TEXT REFERENCES generation_jobs(id);
