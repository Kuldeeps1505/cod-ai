import json
import logging
import os
import re
from datetime import UTC, datetime

from prometheus_client import REGISTRY, Counter, Gauge, Histogram, generate_latest
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.exposition import CONTENT_TYPE_LATEST

from .database import database, pool_stats

HTTP_REQUESTS = Counter("codai_http_requests_total", "HTTP requests", ("method", "route", "status"))
HTTP_DURATION = Histogram("codai_http_request_seconds", "HTTP request duration", ("method", "route"))
RATE_CHECKS = Counter("codai_rate_checks_total", "Rate limit outcomes", ("scope", "outcome"))
PROVIDER_DURATION = Histogram(
    "codai_provider_request_seconds", "Provider call duration", ("operation", "outcome")
)
CIRCUIT = Gauge("codai_image_provider_circuit_state", "Process-local state: 0 closed, 1 open, 2 half-open")

_SECRET = re.compile(r"(Bearer\s+\S+|hf_[A-Za-z0-9]+|(?:postgres(?:ql)?|redis(?:s)?)://[^\s]+)", re.I)


class JsonLogs(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        message = _SECRET.sub("[redacted]", record.getMessage())
        return json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
                "level": record.levelname,
                "service": os.getenv("CODAI_SERVICE", "api"),
                "logger": record.name,
                "message": message,
            }
        )


def configure_logs() -> None:
    root = logging.getLogger()
    root.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    if not root.handlers:
        root.addHandler(logging.StreamHandler())
    for handler in root.handlers:
        handler.setFormatter(JsonLogs())
    logging.getLogger("uvicorn.access").disabled = True
    for name in ("httpx", "httpcore", "botocore", "huggingface_hub"):
        logging.getLogger(name).setLevel(logging.WARNING)


class DatabaseMetrics:
    def describe(self):
        return []

    def collect(self):
        stats = pool_stats()
        for statistic in ("pool_size", "pool_available", "requests_waiting", "requests_wait_ms"):
            metric = GaugeMetricFamily(f"codai_db_{statistic}", "PostgreSQL pool statistic")
            metric.add_metric([], stats.get(statistic, 0))
            yield metric
        try:
            with database() as db:
                rows = db.execute(
                    "SELECT kind, state, COUNT(*) AS count FROM generation_jobs GROUP BY kind, state"
                ).fetchall()
                totals = db.execute(
                    "SELECT COUNT(*) AS count, COALESCE(SUM(size_bytes), 0) AS bytes FROM design_assets"
                ).fetchone()
        except Exception:
            available = GaugeMetricFamily(
                "codai_metrics_database_up", "Availability of database-derived metrics"
            )
            available.add_metric([], 0)
            yield available
            return
        available = GaugeMetricFamily("codai_metrics_database_up", "Availability of database-derived metrics")
        available.add_metric([], 1)
        yield available
        jobs = GaugeMetricFamily("codai_jobs", "Durable jobs by kind and state", labels=["kind", "state"])
        for row in rows:
            jobs.add_metric([row["kind"], row["state"]], row["count"])
        yield jobs
        storage = GaugeMetricFamily("codai_asset_bytes", "Bytes referenced by generated asset metadata")
        storage.add_metric([], float(totals["bytes"]))
        yield storage


REGISTRY.register(DatabaseMetrics())


def metrics_body() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
