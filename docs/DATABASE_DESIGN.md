# Database design

```mermaid
erDiagram
  USERS ||--o{ USER_SESSIONS : authenticates
  USERS ||--o{ WORKSPACE_MEMBERS : joins
  WORKSPACES ||--o{ WORKSPACE_MEMBERS : grants
  USERS ||--o{ PROJECTS : owns
  WORKSPACES o|--o{ PROJECTS : contains
  BRAND_KITS o|--o{ PROJECTS : guides
  PROJECTS ||--o{ PROJECT_VERSIONS : versions
  PROJECTS ||--o| EDITOR_DOCUMENTS : edits
  PROJECT_VERSIONS ||--o{ REVIEW_LINKS : shares
  REVIEW_LINKS ||--o{ REVIEWER_FEEDBACK : receives
  PROJECT_VERSIONS ||--o{ REVISION_ITEMS : proposes
  PROJECT_VERSIONS ||--o{ VERSION_ANNOTATIONS : annotates
  PROJECT_VERSIONS ||--o{ VERSION_APPROVALS : decides
  USERS ||--o{ GENERATION_JOBS : submits
  GENERATION_JOBS ||--o{ JOB_ATTEMPTS : records
  GENERATION_JOBS ||--o{ AI_USAGE_RECORDS : measures
  GENERATION_JOBS o|--o{ DESIGN_ASSETS : publishes
  USERS ||--o{ CONVERSATIONS : owns
  CONVERSATIONS ||--o{ CONVERSATION_MESSAGES : contains
  USERS ||--o{ OAUTH_CREDENTIALS : authorizes
  USER_SESSIONS ||--o{ OAUTH_STATES : binds
  USERS ||--o{ AUDIT_EVENTS : performs
  USERS ||--o{ VARIANT_GROUPS : compares
  VARIANT_GROUPS ||--o{ VARIANT_PREFERENCES : records
```

Migrations are ordered SQL files applied by `python backend/migrate.py`. A PostgreSQL transaction-level advisory lock or SQLite write transaction serializes migration runs. The version table is checked by readiness. Migrations 001–007 are additive. The shared SQL retains hex identifiers, UTC ISO timestamps and JSON text for compatibility with existing databases and the SQLite development path. Domain schemas and foreign keys enforce relationships. Use a separate planned migration for native PostgreSQL UUID, TIMESTAMPTZ and JSONB where query patterns justify it.

Each application process owns its pool. The default pool starts at 2 and can grow to 10 connections. Checkout has a five-second default. Across two API processes and three worker children at those defaults, capacity is at most 50 application connections before adding the scheduler and operational clients. Size pools using the process count, maintenance connections and actual database capacity.

Version creation locks the project row before allocating `MAX(version_number)+1`. A unique constraint enforces the invariant. Image objects are written before the row commit and cleaned up on ordinary failures. Workspace membership and ownership are checked against the same project before access.

Project and job lists use ID-based cursors. Jobs order by creation time and ID. Gallery and review activity use bounded recent lists. Job admission uses a single short guard-row transaction for capacity and idempotency. A high-throughput deployment should measure this row and partition admission only when needed.

Local validation includes a concurrent version test against PostgreSQL and an `EXPLAIN ANALYZE` query over the version lookup. Follow the [deployment guide](DEPLOYMENT_GUIDE.md) for backups and migration order. Restore a backup into an isolated database to verify legacy import before changing a live deployment.
