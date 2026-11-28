# Failure recovery

```mermaid
flowchart TD
  A[Job runs under a database lease] --> B{Outcome}
  B -- success --> C[Commit result and metadata]
  B -- transient failure --> D[Record attempt and set retry schedule]
  B -- permanent failure --> E[Retain failed job and reason]
  B -- process dies --> F[Scheduler finds expired lease]
  F --> D
  D --> G{Attempts remaining}
  G -- yes --> H[Dispatch a new delivery]
  H --> A
  G -- no --> E
  E --> I[Owner inspects and can manually retry]
```

| Incident | Expected response and operator action |
| --- | --- |
| Image provider timeout or rate limit | Retryable error and backoff with a bounded attempt count. Pause dispatch growth if the provider remains unavailable. |
| Redis stops accepting requests | New API traffic subject to limits receives 503. Durable job rows survive. Restore Redis and verify scheduler dispatch and queue recovery. |
| PostgreSQL unavailable | Readiness fails and DB-backed functionality returns a safe error. Restore connectivity and reconcile stuck leases after recovery. |
| Worker terminates during processing | Recovery detects an expired fence and records an interrupted attempt. The next worker claims a new attempt. |
| Storage object write fails | Result and asset metadata stay unpublished. Ordinary cleanup removes already-written objects. Inventory handles crashed uploads later. |
| Duplicate job message | An active or terminal job rejects another claim. A stale lease cannot commit successful metadata. |
| Volume or API restart | Load project and conversation records from PostgreSQL and resumable jobs through the job history. Recover local storage from its volume when used in development. |
| Queue saturated | Admission returns 429 for account capacity and 503 for global queue capacity. Clients receive a retry interval. |
| Drive upload response lost | Inspect the destination before manually replaying. Automatic replay is disabled for ambiguous external effects. |

Initial SLO candidates are 99.5% monthly authenticated API availability, 95% of successful reads below 250 ms under the supported staging load, and 95% of admitted generation jobs reaching a terminal state within two minutes with a responsive configured provider. These are proposals. The local benchmark measures the API under a short controlled workload. It does not establish production error budgets or live provider completion times.

Restore the database and media to an isolated environment before switching the application to recovered data. Check schema readiness, version downloads, authentication, a queued job and review-link scope together. See the [deployment guide](DEPLOYMENT_GUIDE.md).
