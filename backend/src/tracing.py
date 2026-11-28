import os
from functools import lru_cache


@lru_cache
def configure_tracing():
    if not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return None
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.botocore import BotocoreInstrumentor
    from opentelemetry.instrumentation.celery import CeleryInstrumentor
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create({"service.name": os.getenv("CODAI_SERVICE", "codai-api")})
    )
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(timeout=3)))
    trace.set_tracer_provider(provider)
    PsycopgInstrumentor().instrument(capture_parameters=False)
    HTTPXClientInstrumentor().instrument()
    RedisInstrumentor().instrument()
    BotocoreInstrumentor().instrument()
    CeleryInstrumentor().instrument()
    return provider


def instrument_api(app) -> None:
    if configure_tracing() is None:
        return
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    # Request URLs for these paths may contain capabilities or authorization codes.
    FastAPIInstrumentor.instrument_app(
        app,
        excluded_urls=r"/reviews/|/drive/oauth-callback|/metrics|/health/",
        http_capture_headers_server_request=[],
        http_capture_headers_server_response=[],
    )
