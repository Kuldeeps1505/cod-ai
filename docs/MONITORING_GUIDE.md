# Monitoring guide

Start the local monitoring profile.

```bash
docker compose --profile observability up -d
```

Open [Grafana](http://localhost:3001) with username `admin` and the generated `GRAFANA_PASSWORD`. The CoD AI operations dashboard shows request rates and status, P95 latency, PostgreSQL pool usage, queue states, Redis limit outcomes and stored asset bytes. [Prometheus](http://localhost:9090) scrapes the API every 15 seconds.

The API exposes `/health/live`, `/health/ready` and `/metrics`. Liveness is process-only. Readiness checks the expected schema and configured database, broker and bucket. Staging and production metrics require a configured `METRICS_TOKEN` supplied as a bearer token, plus network restrictions at the ingress.

Set `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318` for a local trace run. Restart backend and workers under that environment. The collector uses a debug exporter by default. Application spans cover FastAPI, psycopg, Redis, Celery, HTTPX and S3-compatible requests. The app excludes public review and OAuth callback URLs from HTTP spans. Verify correlation and add an approved telemetry sink before retaining traces.

Process-level metrics should be scraped per API process. Durable queue counts are derived from PostgreSQL and should be aggregated without multiplying a shared count by replica count. Worker job status and attempts are available in PostgreSQL. Provider timing is recorded in worker processes and successful job usage records. The bundled Prometheus instance scrapes the API. A deployed worker exporter or collector pipeline is needed for a combined provider histogram and circuit-state view.

Watch sustained PostgreSQL acquisition delay, active queue depth, repeated provider errors, saturation responses, old leases, permanent job failures and availability of the metrics query. Keep user and job IDs out of metric labels. Structured logs include route templates, request IDs and job identifiers for investigation.
