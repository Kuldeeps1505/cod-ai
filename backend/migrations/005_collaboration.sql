CREATE TABLE brand_kits (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES users(id),
    workspace_id TEXT REFERENCES workspaces(id),
    name TEXT NOT NULL,
    config_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX brand_kits_owner_idx ON brand_kits(owner_id, id);
ALTER TABLE projects ADD COLUMN brand_kit_id TEXT REFERENCES brand_kits(id) ON DELETE SET NULL;
CREATE TABLE version_annotations (
    id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL REFERENCES project_versions(id) ON DELETE CASCADE,
    author_id TEXT NOT NULL REFERENCES users(id),
    x REAL NOT NULL CHECK(x >= 0 AND x <= 1),
    y REAL NOT NULL CHECK(y >= 0 AND y <= 1),
    comment TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX version_annotations_version_idx ON version_annotations(version_id, created_at);
CREATE TABLE version_approvals (
    version_id TEXT NOT NULL REFERENCES project_versions(id) ON DELETE CASCADE,
    reviewer_id TEXT NOT NULL REFERENCES users(id),
    decision TEXT NOT NULL CHECK(decision IN ('approved', 'changes_requested')),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (version_id, reviewer_id)
);
CREATE TABLE variant_groups (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES users(id),
    variant_a TEXT NOT NULL REFERENCES design_assets(id),
    variant_b TEXT NOT NULL REFERENCES design_assets(id),
    data_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX variant_groups_owner_idx ON variant_groups(owner_id, id);
CREATE TABLE variant_preferences (
    group_id TEXT NOT NULL REFERENCES variant_groups(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    preference TEXT NOT NULL CHECK(preference IN ('variant_a', 'variant_b')),
    comment TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (group_id, user_id)
);
