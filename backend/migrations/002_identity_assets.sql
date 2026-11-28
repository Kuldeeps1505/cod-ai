CREATE TABLE users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL,
    app_role TEXT NOT NULL DEFAULT 'user' CHECK(app_role IN ('user', 'admin')),
    created_at TEXT NOT NULL
);
CREATE TABLE workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE workspace_members (
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK(role IN ('owner', 'administrator', 'editor', 'reviewer', 'viewer')),
    PRIMARY KEY (workspace_id, user_id)
);
CREATE INDEX workspace_members_user_idx ON workspace_members(user_id, workspace_id);
CREATE TABLE user_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE INDEX user_sessions_expiry_idx ON user_sessions(expires_at);
ALTER TABLE projects ADD COLUMN owner_id TEXT REFERENCES users(id);
ALTER TABLE projects ADD COLUMN workspace_id TEXT REFERENCES workspaces(id);
CREATE INDEX projects_workspace_idx ON projects(workspace_id, id);
ALTER TABLE review_links ADD COLUMN expires_at TEXT;
CREATE TABLE design_assets (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES users(id),
    storage_key TEXT NOT NULL UNIQUE,
    mime_type TEXT NOT NULL,
    size_bytes BIGINT NOT NULL CHECK(size_bytes >= 0),
    checksum TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX design_assets_owner_idx ON design_assets(owner_id, id);
CREATE TABLE audit_events (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id),
    action TEXT NOT NULL,
    resource_id TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE oauth_states (
    state_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_hash TEXT NOT NULL REFERENCES user_sessions(token_hash) ON DELETE CASCADE,
    verifier TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE oauth_credentials (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    ciphertext TEXT NOT NULL,
    PRIMARY KEY (user_id, provider)
);
CREATE TABLE conversations (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    brief_json TEXT NOT NULL,
    questions_asked INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    PRIMARY KEY (user_id, id)
);
