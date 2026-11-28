# CoD AI

CoD AI is a design workspace for generating visual concepts, gathering AI and human feedback, and refining designs into versioned projects. The browser studio can create image variations from a conversation, compare concepts, produce campaign assets and platform exports, and send a design to Google Drive once the user connects their account.

## Run locally

Install Docker with Compose, then run from the repository root.

```bash
python3 scripts/dev_env.py
docker compose up --build
```

Open [CoD AI](http://localhost:3000) and create an account. The development stack explicitly selects mock image and vision providers. The API, PostgreSQL, Redis broker, scheduler, Celery worker and private MinIO bucket still participate in the workflow. The one-shot bootstrap service applies additive database migrations and initializes the private bucket before request and worker services start.

Use the deployment guide for a native Python and Node setup, credentials for FLUX and Google Drive, migrations, monitoring and AWS prerequisites. Use the demonstration guide for a walkthrough from the first prompt through a reviewed revision.

- [Deployment guide](docs/DEPLOYMENT_GUIDE.md)
- [Demonstration guide](docs/DEMO_GUIDE.md)
- [System design](docs/SYSTEM_DESIGN.md)
- [API documentation](docs/API_DOCUMENTATION.md)
- [Test report](docs/TEST_REPORT.md)
- [Performance measurements](docs/PERFORMANCE_BENCHMARKS.md)

## Architecture

Next.js serves the studio, dashboard, canvas editor and scoped review pages. FastAPI handles identity, project access, request validation and job admission. PostgreSQL owns sessions, workspace memberships, version history, conversations, asset metadata and durable job state. Redis provides distributed limits and carries Celery messages. Workers perform generation, review, image processing, batch and export jobs. Private asset bytes live in MinIO or S3. In development, SQLite and local storage support running without infrastructure.

The browser gets a job identifier after submission and can follow progress or reopen results after a refresh. Workers can receive the same delivery more than once. PostgreSQL leases fence result publication and commit completed job metadata with its assets.

## Engineering record

Read the [initial audit](docs/INITIAL_AUDIT.md), [architecture decisions](docs/ARCHITECTURE_DECISIONS.md) and [implementation progress](docs/IMPLEMENTATION_PROGRESS.md) for completed work and open items. The [portfolio notes](docs/PORTFOLIO.md) and [interview walkthrough](docs/INTERVIEW_PREPARATION.md) describe the implementation and measured runs.
