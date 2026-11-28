# Deployment guide

## Local Compose

Run from the repository root.

```bash
python3 scripts/dev_env.py
docker compose up --build
```

The bootstrap container runs `python migrate.py` through `bootstrap.py` and ensures a private MinIO bucket. The API starts on [port 8000](http://localhost:8000/health/ready) and the browser starts on [port 3000](http://localhost:3000). For a staged local startup with explicit steps:

```bash
docker compose up -d postgres redis minio
docker compose run --rm --build bootstrap
docker compose up -d backend worker scheduler frontend
docker compose ps
```

Restart migrations explicitly when releasing a change.

```bash
docker compose run --rm --build bootstrap
docker compose up -d --build backend worker scheduler frontend
```

Stop processes with `docker compose down`. Docker volumes preserve data. The optional monitoring profile is available through `docker compose --profile observability up -d`. See the [monitoring guide](MONITORING_GUIDE.md).

## Native development and tests

Use Python 3.11.5 or newer in the 3.11 series and Node.js 24.

```bash
python3.11 -m venv .venv
. .venv/bin/activate
pip install --require-hashes -r backend/requirements-dev.lock
npm --prefix frontend ci
export CODAI_ENV=development CODAI_PROJECT_DB=/tmp/codai-native.sqlite3
export AI_IMAGE_MODE=mock AI_VISION_MODE=mock JOB_EXECUTION=inline
python backend/migrate.py
uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

In another terminal use `npm --prefix frontend run dev` and open `http://localhost:3000`. To run native workers with PostgreSQL and Redis, set `DATABASE_URL`, `REDIS_URL` and storage settings in all process environments, use `JOB_EXECUTION=worker`, and leave `CODAI_PROJECT_DB` unset. Apply migrations before starting:

```bash
cd backend
python migrate.py
celery -A src.worker:app worker -Q generation,review,image_processing,batch,exports --concurrency=3
```

Start the scheduler in its own terminal under the same environment.

```bash
cd backend
celery -A src.worker:app worker -Q maintenance --beat --schedule=/tmp/codai-beat --concurrency=1
```

Run tests from the repository root.

```bash
pytest -m 'not integration' backend/tests
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend exec -- playwright install chromium
npm --prefix frontend test
npm --prefix frontend run build
```

Set `CODAI_TEST_DATABASE_URL`, `CODAI_TEST_REDIS_URL`, `CODAI_TEST_S3_ENDPOINT` and matching S3 credentials to run `pytest -m integration backend/tests`. Test fixtures create and remove isolated database schemas. Point them only at disposable test dependencies. See the [CI workflow](../.github/workflows/ci.yml) for the container test setup.

## Credentials and backups

- Live FLUX and Qwen use `HF_TOKEN`, configured model IDs and provider mode. Set `AI_IMAGE_MODE=provider` and leave `AI_VISION_MODE` unset or set it to provider. Verify availability, rate limits and cost budgets with the chosen account.
- Google Drive requires a web OAuth client, its registered redirect URL and `DRIVE_ENCRYPTION_KEYS`. Generate a Fernet key with `python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'` and place it in the secret store. Comma-separated values support decryption during rotation with the active key first. Users reconnect legacy integrations individually.
- Before migrations, use `pg_dump --format=custom --file=codai.backup "$DATABASE_URL"` against the intended database and back up its bucket and any local version files. For a SQLite installation use the SQLite online backup command or copy the database while all writers are stopped.
- Review `python backend/migrate_sqlite_to_postgres.py --help` before a legacy copy. It requires an empty destination and can copy image files. Run `python -m src.maintenance copy-versions` from `backend` with S3 configured to store existing local versions in a private bucket. Preserve the source until the version file count and download checks pass.
- Do not down-migrate these releases by dropping tables. Roll back the application image to a schema-compatible revision. Where a restored baseline is needed, recover into a separate database and bucket and repoint the services after verification.

## Optional AWS staging

The Terraform template builds a VPC with public ALB subnets and private workload, database and Redis subnets. It provisions ECS Fargate, an encrypted RDS PostgreSQL instance, ElastiCache with TLS and failover, S3 and CloudWatch. The ALB routes `/api/*` to FastAPI and other paths to Next.js. Both use the same browser origin. The template defaults to zero running application tasks.

Validate without provisioning:

```bash
terraform -chdir=infra/aws init -backend=false
terraform -chdir=infra/aws fmt -check
terraform -chdir=infra/aws validate
```

Staging needs approved AWS access, an ACM certificate, DNS, published versioned images and a secret map containing at least `DATABASE_URL` and `HF_TOKEN`. Use a restricted application database role. Obtain deployment and spending approval before planning or applying resources in an account. Use approved encrypted remote Terraform state. Run the migration task in the application's private subnets first. Inspect its exit code, then enable services and test readiness, login, job completion and an authorized download. Roll back an application deployment by selecting the previous known task definition and restoring desired service counts. Preserve schema and object access during rollback.

Charges may include NAT hourly and data usage, ALB capacity, ECS CPU/memory, RDS and snapshots, ElastiCache nodes, S3 and CloudWatch retention. The template includes a single NAT and a single-AZ default RDS instance. Set resilience and sizing from observed traffic and outage requirements. The template was validated with the AWS provider. No resources were provisioned. Review costs with the [AWS Pricing Calculator](https://calculator.aws/).
