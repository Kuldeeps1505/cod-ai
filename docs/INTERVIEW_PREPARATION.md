# CoD AI system design interview

Start with the original path. One FastAPI request parsed a brief, called inference, wrote a local file and returned a public filename. Now a browser starts a user session, API and worker processes share a PostgreSQL model, an accepted job can survive Redis or API restarts, and the app checks ownership before serving the produced asset.

## Design questions and answers

| Concept | Meaning and implementation in CoD AI | Trade-off, failure and interview answer |
| --- | --- | --- |
| Monolith and microservices | A monolith keeps domain code and releases together. Independent services split contracts, data and ownership. API and workers use the same backend package. | **Why keep it together?** Projects, authorization and job publication share transactions. Separate process roles provide independent capacity without introducing remote business calls. |
| Modular monolith | Modules separate HTTP, persistence, identity, providers, storage and workers. See `src/api_routes.py` and `src/operations.py`. | **Where would you split?** First isolate a resource-heavy worker queue. Extract a business service only if its data or ownership becomes independent. |
| SOLID | Single responsibility and interface segregation keep route validation, access checks, storage and inference focused. | **Which principle mattered most?** Separating persistence and authorization from route handlers made project permissions testable without running providers. |
| Dependency injection | FastAPI injects a `Principal` through `Depends(require_user)`. Tests substitute deterministic provider functions. | **How do you test a private route?** Establish a real session and test a second user against the same route. Test external providers via controlled adapters. |
| Repository pattern | `project_store.py` and `job_store.py` own SQL and transaction boundaries. | **Why avoid a generic repository?** Resource predicates and lease transitions need explicit SQL. A generic CRUD layer would hide the invariants. |
| Strategy and adapter | Storage chooses local or S3 access behind the same small interface. FLUX and vision calls translate application inputs to the Hugging Face contract. | **How would another provider fit?** Implement the inference contract and map its errors, dimensions and capabilities. The domain workflow should retain the same job result schema. |
| Connection pooling | psycopg reuses connections within one process and checks them on checkout. | **How do you size it?** Multiply maximum connections by API, worker and scheduler process counts, then reserve database capacity for operations. |
| ACID transactions | A transaction makes related records durable together. A job result and its asset metadata commit together. | **What cannot share the transaction?** Object and Drive calls span other systems. Stage object bytes and publish references only from the active attempt. |
| Isolation levels | PostgreSQL's default read-committed isolation works with explicit locks on contested rows. | **Why not use serializable everywhere?** It changes throughput and adds retries. Lock the actual project row or guard row around its invariant. |
| Race conditions | Multiple writers previously selected the same next version number. | **How was it reproduced safely?** Concurrent real PostgreSQL requests uploaded independent images. The test verifies a contiguous, unique version sequence. |
| Pessimistic and optimistic locking | Project allocation uses a row lock. Conversation and editor updates compare expected revisions. | **When choose each?** Lock a short critical section whose conflict rate is predictable. Use expected revisions for browser edits that may wait a long time. |
| Database indexing | Owner and cursor indexes support job/gallery queries. Foreign-key indexes support version, membership and feedback access. | **What is the cost?** More index storage and write work. Measure real query plans before adding indexes. |
| Query optimization | Version lookup was checked with `EXPLAIN ANALYZE` on local PostgreSQL. Job lists use a compound cursor. | **What does the plan prove?** The local query path and timing for the tested data. A large or skewed dataset can change the planner's choice. |
| Cache-aside | The scraper loads a validated color from Redis or fetches and stores it with a short TTL. | **What if Redis fails?** The scraper can continue without the color cache. Distributed rate limiting fails closed when its configured Redis is unavailable. |
| Cache invalidation | The brand key is versioned and expires within ten minutes. Durable brand edits are read from their database records. | **Why keep sessions out of the cache?** Database validation preserves immediate logout across replicas and avoids revocation races. |
| Distributed rate limiting | A namespaced Redis Lua counter sets a TTL atomically. | **Why use Lua?** The first increment and expiry belong to one Redis operation. Independent replicas compute the same window and identity key. |
| Horizontal and vertical scaling | Replicate API processes or worker pools and tune resources for each job type. | **What bottleneck remains?** Shared database connection capacity and a serial admission guard can cap throughput. Scale from measured pool and queue behavior. |
| Load balancing | Terraform configures an HTTPS ALB and target groups for Next.js and FastAPI. | **What do you health-check?** Use API readiness for the database/broker/bucket contract and liveness for the process. The cloud template was validated without deploying it. |
| Message queues and producer-consumer | The scheduler publishes a job ID to a named Redis-backed Celery queue. Workers claim it later. | **What is in the message?** A job ID. Prompts and state are read from PostgreSQL and governed by the application. |
| At-least-once delivery | Broker delivery or reconciliation can repeat an ID. | **Is provider execution exactly once?** No. A second provider call may occur after a crash. The database fence prevents duplicate successful publication. |
| Idempotency | An account and request key identify repeated submissions. Payload hashes detect reuse with different input. | **What happens during concurrent submissions?** The guarded transaction and uniqueness constraint return one job identity. |
| Event-driven architecture and transactional outbox | Job rows are the dispatch outbox for admitted work. Maintenance reconciles rows without current dispatch reservations. | **Why store a row before sending?** It closes the commit-to-publish gap by allowing replay. General business-event publishing remains a proposed extension. |
| Eventual consistency | Job state eventually reflects work after the API accepts it. SSE or polling updates the browser without retaining an open generation request. | **What can a user see briefly?** A pending job and no asset. Assets are visible only after database publication. |
| Exponential backoff and jitter | Retryable failures schedule bounded attempts with increasing delays and randomized spread. | **What should never retry automatically?** Permanent validation errors and ambiguous Drive writes. |
| Circuit breaker | The image adapter closes after successful requests, opens at the failure threshold, and permits a half-open probe after cooldown. | **Why process-local?** It limits one worker's failures cheaply. A shared breaker would need a reliable distributed probe lease and monitoring. |
| Backpressure | Guarded account and global limits reject excess jobs. Worker concurrency and batch caps prevent uncontrolled work. | **How do overload responses differ?** HTTP 429 indicates account limits and 503 indicates saturated shared capacity. Both carry Retry-After. |
| Dead-letter handling | Failed jobs and all attempts are retained in PostgreSQL. Owners can retry after inspecting the reason. | **Why keep failures in the database?** The UI can explain and replay a job even if broker state has been lost. |
| Fault tolerance | Leases, reconciliation and repeatable migrations give recovery paths across process and broker restarts. | **What happens after termination?** A stale attempt loses its publish fence and a new attempt can be dispatched. |
| High availability | Shared state supports replicas. The Terraform Redis configuration uses failover. | **What is still single-domain?** The sample template has a single NAT and default single-AZ RDS. Multi-AZ disaster recovery remains an operating decision. |
| Object storage | Bucket keys store bytes at independent locations. Metadata controls the private download. | **How do you handle cross-store failure?** Fail publication, delete staged assets when possible and inventory orphan candidates after hard crashes. |
| Authentication and authorization | Argon2id supports login. Session cookies authenticate. Workspace permission sets authorize project operations. | **Why return private 404s?** It avoids exposing existence of another account's resources. |
| OAuth security | Drive uses state, PKCE, a session binding, encrypted token storage and least required scope. | **What seeds OAuth identity?** An existing CoD AI session. Drive authorization is separate from optional Google login. |
| Distributed tracing | OTel instruments HTTP, SQL, Redis, Celery and S3. Sensitive URL routes are excluded. | **How is context propagated?** Instrumentation injects Celery delivery context. Durable correlation IDs carry independent request tracking. Validate a live sink before relying on sampled traces. |
| Observability | Prometheus reports bounded labels. Structured logs and attempts help explain failures. | **What would you alert on?** Readiness, a rising wait queue, stalled leases, failed jobs and repeated provider errors. |
| CI/CD | PR jobs lint, type-check, test and audit. Image builds include smoke checks and gated registry publishing. | **How does rollback work?** Restore known image/task definitions and maintain schema compatibility. AWS applies require explicit authorization. |
| Containerization | Multi-stage images install locked dependencies and execute app processes as non-root. | **What does Compose demonstrate?** Reproducible wiring and persistent volumes. Unit and real local service tests are separate from image-runtime verification. |
| AI provider abstraction | Text extraction, image generation and vision evaluation have separate functions and typed outputs. | **Can you swap a model freely?** Input and output compatibility, dimensions, timeout and behavior need verification. |
| Human-in-the-loop workflows | Human decisions gate revision generation and version publication. | **How do you prevent feedback from automatically changing a design?** Only persisted accepted instructions influence regeneration. The author previews the candidate before publishing a new version. |

## Code to discuss

FastAPI injects the principal before a route can act.

```python
User = Annotated[Principal, Depends(require_user)]
```

Source is [accounts.py](../backend/src/api/accounts.py).

PostgreSQL lock acquisition is local to one project. SQLite begins an immediate write transaction instead.

```python
with _database(write=True) as connection:
    project = connection.locked(
        "SELECT * FROM projects WHERE id = ?", (project_id,)
    ).fetchone()
```

Sources are [project_store.py](../backend/src/project_store.py) and [database.py](../backend/src/database.py).

The worker publishes the job result and asset metadata under one database transaction.

```python
with database(write=True) as db:
    if not job_store.complete(db, job, result):
        return
    assets.commit(db, identifier)
    usage.save(db, identifier, records)
assets.keep = True
```

Sources are [job_runner.py](../backend/src/job_runner.py), [job_store.py](../backend/src/job_store.py) and [assets.py](../backend/src/assets.py).

The highest-scoring evaluated visual candidate wins.

```python
best = max(iterations, key=lambda item: item["score"])
```

Sources are [refinement_agent.py](../backend/src/refinement_agent.py), [design_review.py](../backend/src/design_review.py) and [the result-selection test](../backend/tests/test_jobs.py).

For measured results use the [benchmark report](PERFORMANCE_BENCHMARKS.md). For deployment and operational design use the [Terraform source](../infra/aws) and [monitoring guide](MONITORING_GUIDE.md).
