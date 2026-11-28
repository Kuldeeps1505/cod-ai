# Implementation plan

| Order | Priority | Work | Verification gate |
| --- | --- | --- | --- |
| 1 | P0 | Versioned additive schema, pooled connections, transactional version allocation, identity and workspace policies, explicit legacy claims. | Original project workflows plus concurrent writes and account/workspace isolation. |
| 2 | P0 | Private asset IDs, scoped and expiring review links, per-user Drive OAuth, SSRF controls, rate limits, bounded inputs, safe errors, log controls. | Route and security regression tests without network or provider credentials. |
| 3 | P0 | Provider failure handling, conversation-aware design brief updates, dimensions and exact text, central frontend URLs, generated-file cleanup. | Deterministic workflows and frontend production build. |
| 4 | P1 | Modular services and durable conversations, Redis and Celery, durable job state, idempotency, bounded retries and recovery, progress delivery, S3-compatible storage. | Integrated database, broker, worker and private-object tests. |
| 5 | P1 | Visual evaluation and refinement, provenance, revision approvals, brand kits, tests, container stack, CI, telemetry and operational documentation. | Deterministic provider tests, integration and recovery runs, security scans and measured load tests. |
| 6 | P2 | Job dashboard, richer collaboration and editing, variant preference history, optional cloud infrastructure templates and interview walkthroughs. | End-to-end frontend and infrastructure validation. |
| 7 | P3 | Consider additional providers, embedding retrieval and infrastructure expansion once measured demand warrants them. | Document scope and trade-offs. |
