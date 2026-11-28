CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    brief_json TEXT NOT NULL,
    current_version INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project_versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    label TEXT NOT NULL,
    change_notes TEXT NOT NULL,
    filename TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    review_json TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(project_id, version_number)
);
CREATE TABLE IF NOT EXISTS review_links (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    version_id TEXT NOT NULL REFERENCES project_versions(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS reviewer_feedback (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    version_id TEXT NOT NULL REFERENCES project_versions(id) ON DELETE CASCADE,
    review_link_id TEXT NOT NULL REFERENCES review_links(id) ON DELETE CASCADE,
    reviewer_name TEXT NOT NULL,
    clarity INTEGER NOT NULL CHECK(clarity BETWEEN 1 AND 5),
    usability INTEGER NOT NULL CHECK(usability BETWEEN 1 AND 5),
    requirement_fit INTEGER NOT NULL CHECK(requirement_fit BETWEEN 1 AND 5),
    visual_appeal INTEGER NOT NULL CHECK(visual_appeal BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS revision_items (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    version_id TEXT NOT NULL REFERENCES project_versions(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    instruction TEXT NOT NULL,
    reason TEXT NOT NULL,
    decision TEXT NOT NULL DEFAULT 'pending',
    final_instruction TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(project_id, version_id, source_type, source_id)
);
CREATE INDEX IF NOT EXISTS idx_review_feedback_link_created
    ON reviewer_feedback(review_link_id, created_at);
CREATE INDEX IF NOT EXISTS idx_review_feedback_project_version
    ON reviewer_feedback(project_id, version_id, created_at);
CREATE INDEX IF NOT EXISTS idx_revision_items_project_created
    ON revision_items(project_id, created_at);

