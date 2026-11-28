# Portfolio and resume notes

CoD AI is an AI-assisted design and collaboration platform built with Next.js, FastAPI and PostgreSQL. Its core engineering challenge is keeping private media and project state consistent while long-running AI and image workloads execute independently from the API.

## Resume bullets

- Refactored a synchronous FastAPI design pipeline into a modular backend with PostgreSQL-backed job state and Celery workers. Added idempotent submission, fenced result publication, retry backoff and queue limits.
- Implemented Argon2id account authentication, workspace authorization, expiring review capabilities and private S3-compatible asset delivery. Verified isolation across accounts and supported explicit claims of legacy projects.
- Added transactional version allocation and vision-based refinement that compares generated images against a structured rubric. Connected review feedback and approved changes to previewed, versioned revisions.
- Built a Next.js dashboard and canvas editor, added dependency checks and CI workflows, and verified end-to-end generation and collaboration against local PostgreSQL, Valkey, Celery and MinIO.
- Measured project-read P95 of 5 ms after the upgrade and 20 ms on the original version in a 10-user local Locust run. Recorded queue saturation and completion timings separately using mock generation.

Keep the hardware, test duration, provider mode and scope with any metric you present. See [benchmark results](PERFORMANCE_BENCHMARKS.md), [the system design](SYSTEM_DESIGN.md) and [the demonstration guide](DEMO_GUIDE.md).
