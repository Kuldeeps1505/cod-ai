# Distributed systems

```mermaid
stateDiagram-v2
  [*] --> PENDING
  PENDING --> QUEUED: reserve for delivery
  PENDING --> PROCESSING: valid early delivery
  QUEUED --> PROCESSING: claim lease
  RETRYING --> PROCESSING: retry delivery after delay
  PROCESSING --> COMPLETED: commit result and asset rows
  PROCESSING --> RETRYING: retryable failure or stale lease
  PROCESSING --> FAILED: permanent error or retry exhausted
  FAILED --> PENDING: owner explicitly retries
  PENDING --> CANCELLED
  QUEUED --> CANCELLED
  RETRYING --> CANCELLED
```

Admission and publication are separate transactions. A job row stores the normalized request, identity, state and dispatch timestamp. The maintenance process reserves ready rows, sends IDs through Redis and retries missed reservations after 30 seconds. A crash between PostgreSQL commit and broker send leaves dispatchable work. Messages can arrive multiple times through redelivery or reconciliation.

A worker takes a database lease and records an attempt before work. Renewed ownership is fenced by the lease token. A late or duplicate worker cannot publish results after it loses the lease. The asset blobs may exist before the result commits, but access requires a committed asset row. A hard crash can leave unreferenced objects. The maintenance inventory reports old orphan candidates for review.

Transient provider errors receive capped exponential backoff and jitter. Drive exports have a single automatic attempt because a remote upload may have committed before the client lost the response. Permanent errors stay visible and owners can explicitly retry. Running work cannot be cancelled through the API. Queued and retry-waiting work can be cancelled atomically.

Request budgets include an account job cap, a total active queue cap, bounded batch sizes and a worker concurrency limit. PostgreSQL's guard serializes admission. Redis is required for distributed limits. Defaults apply per process where appropriate and need sizing for GPU providers and memory-intensive background removal.

The browser subscribes to SSE for changes and falls back to polling. PostgreSQL stores progress and results, so reconnecting or using another API replica preserves job history. Redis caches extracted brand colors with a ten-minute TTL. Sessions are checked against PostgreSQL to keep logout and expiry authoritative.

See [failure recovery](FAILURE_RECOVERY.md) and the [Celery Redis broker documentation](https://docs.celeryq.dev/en/latest/getting-started/backends-and-brokers/redis.html).
