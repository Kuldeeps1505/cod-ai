import os
import secrets
from contextlib import asynccontextmanager
from sqlite3 import Error as SQLiteError

from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from psycopg import Error as PostgresError
from psycopg_pool import PoolTimeout
from redis.exceptions import RedisError

from src.api_routes import router
from src.config import settings
from src.database import schema_ready, start_pool, stop_pool
from src.errors import ApiError, install_error_handlers
from src.http import ChunkedBodyLimit, protect_request
from src.limits import redis_client
from src.object_storage import check_storage
from src.telemetry import configure_logs, metrics_body
from src.tracing import instrument_api


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_pool()
    # Raw HTTP access logs include review capabilities and OAuth callback parameters.
    configure_logs()
    try:
        yield
    finally:
        stop_pool()


def create_app() -> FastAPI:
    config = settings()
    app = FastAPI(
        title="CoD AI API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None if config.secure else "/docs",
        redoc_url=None if config.secure else "/redoc",
        openapi_url=None if config.secure else "/openapi.json",
    )
    install_error_handlers(app)
    app.add_middleware(ChunkedBodyLimit)
    app.middleware("http")(protect_request)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CoD-Request", "Idempotency-Key"],
        expose_headers=["Retry-After", "X-Request-ID"],
    )
    app.include_router(router, prefix="/api/v1")
    app.include_router(router, prefix="/api", include_in_schema=False)

    @app.get("/")
    def read_root():
        return {"service": "CoD AI"}

    @app.get("/health/live")
    def live():
        return {"status": "live"}

    @app.get("/health/ready")
    def ready():
        try:
            if not schema_ready():
                raise ApiError(503, "DATABASE_MIGRATION_REQUIRED", "Run the database migrations.")
            client = redis_client()
            if client is not None:
                client.ping()
            check_storage()
        except (PostgresError, PoolTimeout, RedisError, SQLiteError, BotoCoreError, ClientError) as exc:
            raise ApiError(
                503, "DEPENDENCY_UNAVAILABLE", "An application dependency is unavailable.", retryable=True
            ) from exc
        return {"status": "ready"}

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request):
        secret = os.getenv("METRICS_TOKEN")
        auth = request.headers.get("authorization", "")
        if (config.secure and not secret) or (
            secret and not secrets.compare_digest(auth, f"Bearer {secret}")
        ):
            raise ApiError(404, "NOT_FOUND", "Resource not found.")
        body, media_type = metrics_body()
        return Response(body, headers={"Content-Type": media_type})

    instrument_api(app)
    return app


load_dotenv()
app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, access_log=False, server_header=False)
