# High-level design

```mermaid
flowchart TD
  B["Browser or guest"] --> EDGE["Same-origin reverse proxy or AWS ALB"]
  EDGE --> WEB["Next.js frontend"]
  EDGE --> API["FastAPI replicas"]
  WEB -. "Local rewrite for /api" .-> API
  API --> DB["PostgreSQL"]
  API --> CACHE["Redis limits and brand metadata cache"]
  API --> S3["Private MinIO or S3"]
  DB --> RELAY["Celery scheduler and maintenance queue"]
  RELAY --> CACHE
  CACHE --> WORKER["Celery workers"]
  WORKER --> DB
  WORKER --> S3
  WORKER --> HF["FLUX and Qwen"]
  WORKER --> DRIVE["Google Drive"]
  API --> PROM["Prometheus and Grafana"]
  API -. traces .-> OTEL["OpenTelemetry collector"]
  WORKER -. traces .-> OTEL
```

The API and worker run the same backend package with independent entry points. Horizontal API scaling requires a shared database, broker and object bucket. Worker scaling can assign capacity to selected queues. A separate scheduler dispatches eligible jobs and runs lease recovery. Additional workloads should have their own worker concurrency before any business module is extracted into a new service.

Production uses TLS at the edge and keeps PostgreSQL, Redis, workers and storage private. Development uses the frontend rewrite and publishes ports to loopback. Application readiness checks connectivity and the migration revision. It excludes external inference calls.
