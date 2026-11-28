# Test report

## Completed verification

| Command or check | Most recent completed result |
| --- | --- |
| `python -m pytest -q -p no:cacheprovider` against a clean baseline archive of `5613d84` | 13 passed, 0 failed, 0 skipped. |
| `python -m pytest -q -p no:cacheprovider backend/tests` with `CODAI_TEST_DATABASE_URL`, `CODAI_TEST_REDIS_URL` and `CODAI_TEST_S3_ENDPOINT` | 42 passed, 0 failed, 0 skipped at the last completed checkpoint. Used real PostgreSQL, Valkey, Celery and MinIO. |
| `npm --prefix frontend test` | 2 passed against isolated SQLite with explicit provider mocks. A separate run with `CODAI_E2E_URL` against PostgreSQL, Valkey, Celery and MinIO also passed both workflows. |
| `npm --prefix frontend run lint` | 0 errors and 11 Next.js image-rendering warnings. The protected image routes use direct browser requests or blobs. |
| `npm --prefix frontend run typecheck` | Passed. |
| `npm --prefix frontend run build` | Production webpack build passed with dashboard, editor, guest review and CSP proxy. A final cache-cold rerun was started after the last frontend refactor. |
| `ruff check backend scripts ops/load` and `ruff format --check backend scripts ops/load` | Passed. |
| `mypy --config-file backend/pyproject.toml backend/src backend/main.py` | Passed across 45 source files. |
| `uv pip sync --require-hashes --python /tmp/codai-locked-venv/bin/python backend/requirements-dev.lock` | Installed 161 packages into a clean temporary environment. |
| `bandit -q -r backend/src backend/main.py -f json` | Zero findings at the completed scan. |
| `pip-audit --disable-pip --require-hashes -r backend/requirements.lock` | Zero known vulnerabilities. |
| npm audit | Zero known vulnerabilities after the Next.js and lockfile upgrades. The initial install reported 12 advisories including one critical. |
| OWASP ZAP 2.17.0 passive check | Zero alerts reported over seven ordinary GET requests to the loopback API. No active testing or authenticated crawl was performed. |
| `docker compose config --quiet` | Passed. Docker denied daemon access for image and Compose runtime verification. |
| `terraform -chdir=infra/aws init -backend=false` and `terraform -chdir=infra/aws validate` | Passed using AWS provider 6.74.0. No AWS plan or apply was performed. |
| Locust project-read and job/batch runs | See [performance benchmarks](PERFORMANCE_BENCHMARKS.md) for actual commands, percentiles, request totals and limits. |

The completed four-case integration checkpoint includes real pooled PostgreSQL concurrent version creation and `EXPLAIN ANALYZE`, API-to-worker dispatch and private object retrieval, recovery after process termination, and Redis/PostgreSQL readiness failure. The browser flows cover registration, login, logout, project creation, auth-scoped previews, durable job history after reload, guest feedback, accepted regeneration, version comparison and restore, and editor persistence.

## Final reruns

After that checkpoint the legacy importer was hardened, the visual message renderer was split from Chat, and project review writeback was moved inside the job completion transaction. Two importer tests were added. Final logs are `/tmp/codai-last-full-tests.log`, `/tmp/codai-last-browser.log`, and `/tmp/codai-last-build.log`. They did not have a confirmed terminal result at handoff.

Use the preparation commands in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) and rerun:

```bash
python -m pytest -q -p no:cacheprovider backend/tests
npm --prefix frontend run typecheck
npm --prefix frontend test
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build
```

Run the full suite with dedicated loopback services and the integration environment variables. CI workflow execution, container image scanning, live providers, real Drive grants, and AWS runtime validation remain outstanding.
