# Architecture decisions

## ADR 001 · Account identity and scoped capabilities · P0

Anonymous generation and public assets made private collaboration impossible. Project tokens only described possession and could not express an account or workspace role. We considered JWT access and refresh tokens, server sessions, and an external identity provider. We selected opaque HttpOnly sessions with Argon2id passwords and database-backed revocation. Browser responses do not expose the session secret in JSON. Project tokens remain a proof for claiming legacy ownership. Guest review tokens stay limited to one version with expiry and revocation. The trade-off is a database lookup on authenticated requests. The database lookup preserves immediate revocation across API replicas. Tests cover logout, expiry, CSRF, claim reuse, workspace and private asset isolation. Optional OAuth sign-in and account recovery remain open.

## ADR 002 · Direct SQL and incremental migrations · P0/P1

Requests initialized schema and opened a PostgreSQL connection repeatedly. Concurrent writes to one project could assign the same version number. The alternatives were an ORM with Alembic or retaining the existing SQL. We kept direct SQL, added psycopg pooling and ordered migrations, and serialized version allocation per project. This preserves SQLite and the legacy importer. The compatibility cost is JSON and dates represented as application-validated text. PostgreSQL concurrency, migration no-op reapplication, query planning and pool checkout were tested locally. Pool limits multiply with process count. Hot projects still serialize version writers.

## ADR 003 · Persistent jobs with at-least-once delivery · P1

Long provider calls occupied requests and progress was lost on disconnect. FastAPI background tasks would still share the API lifecycle. A broker-only design would lose admission records when Redis failed. The selected design uses PostgreSQL job rows as a durable dispatch outbox and Celery with Redis as the execution transport. Leases and attempt history fence result publication. Worker termination, duplicate delivery, queue bounds, retries and process separation were tested. API and workers can scale separately. Admission, polling and state transitions add database traffic. External effects such as Drive uploads cannot participate in the database transaction.

## ADR 004 · Private media through object keys · P0/P1

Public output paths exposed designs and bound each API to one filesystem. Shared disk volumes were considered for development. S3-compatible storage was selected for shared production data, with an explicit local adapter for development and legacy recovery. Asset metadata and permissions remain in PostgreSQL. The API can stream assets or issue configured short-lived signed links. Object publication and database commit are separate operations. A failed attempt is normally cleaned up, and a hard crash can leave an orphan for inventory. The integration suite runs against real MinIO and validates the worker-to-API object path.

## ADR 005 · Visual refinement with human approval · P1

The old refinement critiqued a prompt and selected the last iteration. We considered a third-party orchestration library and a small explicit loop. The selected loop reviews each generated PNG, validates weighted criteria and retains the top candidate. Only approved revision instructions enter project regeneration. The author previews and saves the result as a new version. Tests verify image bytes are evaluated and an earlier candidate can win. Vision adds latency and cost. Persisted criteria and feedback make interpretation possible. Quality calibration against humans and exact image-to-image preservation require follow-up.

## ADR 006 · Retain a modular monolith · P1

The main router mixed application concerns, blocking operations and persistence. We considered service extraction, a single process and a modular backend with separate workers. Separate process entry points for API, worker and scheduler provide independent scaling while preserving shared domain code and a single schema. Tests cover the real broker and service boundaries. Release coordination and dependency sizing are still required. Compose and AWS artifacts describe an operating deployment. GitHub and AWS execution require their own environment validation.

## ADR 007 · Same-origin frontend and Canvas editing · P0/P2

Hardcoded API hosts and bearer tokens in browser storage were coupled to local development. Same-origin routing centralizes URLs and supports session cookies and a nonce-based policy. The locked Next release was patched. The production build explicitly uses webpack, which completed in the local environment. A browser-native Canvas editor persists typed layer state and uses expected revisions for write conflicts. It supports personal projects whose assets are owned by the author. Shared simultaneous editing would require a shared-asset authorization model and merge semantics. Playwright verified login, private download, feedback, accepted revisions, restore, and editor persistence.
