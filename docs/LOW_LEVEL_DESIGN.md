# Low-level design

```mermaid
flowchart LR
  R["Accounts / Projects / Assets / Jobs / Collaboration routes"] --> A["Principal and workspace permissions"]
  R --> V["Pydantic input models"]
  R --> P["Project store and job store"]
  P --> D["SQLite or pooled psycopg adapter"]
  R --> Q["Durable job admission"]
  Q --> D
  W["Celery task"] --> E["Operation dispatcher"]
  E --> AI["FLUX, vision review, brief and prompt logic"]
  E --> IO["Pillow, rembg and Drive"]
  E --> O["Temporary work dir and asset collection"]
  O --> S["Local or S3 storage adapter"]
  E --> F["Fenced result publication"]
  F --> D
```

| Module | Boundary |
| --- | --- |
| `src/api/` | HTTP schemas, identity dependencies, error status and route composition. |
| `identity.py` | Argon2id, opaque sessions, permission sets and audit events. |
| `database.py` | Explicit transactions, migrations, connection pools and SQLite development behavior. |
| `project_store.py` | Project and version records, review capability lookup, feedback and decisions. |
| `job_store.py`, `job_runner.py`, `worker.py` | Durable admission/state, fenced execution and broker delivery. |
| `operations.py` | Shared entry point for queued and explicit inline development execution. |
| `assets.py`, `object_storage.py` | Private metadata lookup, work directories, storage copies and publication. |
| `brief_parser.py`, `flux_client.py`, `design_review.py` | Structured extraction, image inference and vision evaluation. |
| `frontend/src/lib/api.ts` | Session-aware requests, typed operation results, SSE and polling fallback. |

Most synchronous handlers run in FastAPI's worker threadpool. The SSE endpoint awaits authorization and job reads through bounded thread offloading. FLUX variations use bounded concurrency and a provider timeout. The scraper also bounds the number of outstanding fetches. Expensive image operations normally run out of process under Celery's soft and hard task limits.

The upload path validates bytes, MIME type and dimensions with Pillow before storing them. An operation receives a database asset ID and stages data inside a private temporary directory. Storage adapters preserve the application's authorization decision through the local-file and object-storage paths.
