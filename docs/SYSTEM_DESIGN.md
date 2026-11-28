# System design

CoD AI has four main paths. Authors use the studio to generate and edit designs. Workspace members have scoped access to project history and decisions. Invited guests submit feedback on a selected version. Workers process expensive requests independently of the browser and API lifecycle.

| Responsibility | Implementation | Data that survives a restart |
| --- | --- | --- |
| Browser and presentation | Next.js routes, typed API module, React components | Studio and editor reload authoritative records from the API |
| Application | FastAPI modules for accounts, projects, jobs, integrations, collaboration and assets | Project and authorization decisions in PostgreSQL |
| Asynchronous execution | Celery work queues and an independent scheduler | PostgreSQL reservation, attempt, result and progress records |
| Media | Private S3-compatible bucket or the local adapter | Objects and version files, with database metadata |
| Operations | Structured logs, health checks, Prometheus and optional OpenTelemetry | PostgreSQL audit and job history. Telemetry retention depends on its deployment. |

## Changes from the baseline

| Concern | Original | Upgraded |
| --- | --- | --- |
| Access | Project capabilities controlled the main workflow. Generated files and AI operations were public. | Account sessions, workspace authorization and private media. Guest capabilities are version-scoped, expiring and revocable. |
| API | One large router combined blocking work with request handling. | Focused routers. Workers run expensive work under operation-specific limits. |
| Persistence | A new database connection and schema initialization occurred during normal requests. Chat remembered state in the API process. | Per-process pooling, explicit SQL migrations, locked version allocation and durable conversations. |
| AI | Generation could substitute placeholder images on failure. Refinement critiqued prompts and retained the last result. | Explicit development provider modes, classified failures and vision-based candidate ranking. |
| Recovery | Requests held progress and original filesystem assets were local to one replica. | Durable jobs and attempts, bounded retries, a dispatch relay, shared object storage and restart-safe job history. |
| Operations | Local environment examples and ad hoc logs. | Reproducible application dependency locks, Compose, CI jobs, optional AWS Terraform and operational telemetry. |

The trade-off is several independent dependencies and operational state to monitor. PostgreSQL remains the authority for authorization, job state and object references. Redis delivery is recoverable through the durable dispatch record. See [high-level design](HIGH_LEVEL_DESIGN.md), [low-level design](LOW_LEVEL_DESIGN.md), [database design](DATABASE_DESIGN.md) and [failure recovery](FAILURE_RECOVERY.md).
