import logging
import time
import uuid

from fastapi import Request
from starlette.concurrency import run_in_threadpool

from .config import settings
from .errors import ApiError, error_response
from .limits import client_ip, rate_limit
from .telemetry import HTTP_DURATION, HTTP_REQUESTS

logger = logging.getLogger("codai.http")
UNSAFE = {"DELETE", "PATCH", "POST", "PUT"}
MAX_BODY = 11 * 1024 * 1024


async def protect_request(request: Request, call_next):
    request.state.request_id = uuid.uuid4().hex
    started = time.perf_counter()
    try:
        if request.url.path.startswith("/api/"):
            if request.method in UNSAFE:
                origin = request.headers.get("origin")
                if (origin and origin not in settings().origins) or request.headers.get(
                    "x-cod-request"
                ) != "1":
                    raise ApiError(403, "INVALID_REQUEST_ORIGIN", "The request could not be verified.")
                length = int(request.headers.get("content-length", "0"))
                if length < 0 or length > MAX_BODY:
                    raise ApiError(413, "PAYLOAD_TOO_LARGE", "The request exceeds the upload limit.")
            await run_in_threadpool(rate_limit, "general", client_ip(request))
        response = await call_next(request)
    except ApiError as exc:
        response = error_response(
            request, exc.status_code, exc.code, str(exc.detail), exc.retryable, exc.headers
        )
    except ValueError:
        response = error_response(request, 400, "BAD_REQUEST", "The request could not be processed.")
    except Exception as exc:
        logger.error("request_failed request_id=%s type=%s", request.state.request_id, type(exc).__name__)
        response = error_response(request, 500, "INTERNAL_ERROR", "The request could not be completed.")

    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    policy = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    if not settings().secure and request.url.path in {"/docs", "/redoc"}:
        policy = (
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; connect-src 'self'; "
            "script-src 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'unsafe-inline' https://cdn.jsdelivr.net; img-src data: https://fastapi.tiangolo.com"
        )
    response.headers["Content-Security-Policy"] = policy
    if settings().secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"

    route = getattr(request.scope.get("route"), "path", "unmatched")
    duration = time.perf_counter() - started
    HTTP_REQUESTS.labels(request.method, route, response.status_code).inc()
    HTTP_DURATION.labels(request.method, route).observe(duration)
    logger.info(
        "http_request request_id=%s method=%s route=%s status=%s duration_ms=%.1f",
        request.state.request_id,
        request.method,
        route,
        response.status_code,
        duration * 1000,
    )
    return response


class ChunkedBodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in UNSAFE or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        if any(key == b"content-length" for key, _ in scope["headers"]):
            return await self.app(scope, receive, send)
        chunks = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunks.extend(message.get("body", b""))
            if len(chunks) > MAX_BODY:
                request = Request(scope)
                request.state.request_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex
                response = error_response(
                    request,
                    413,
                    "PAYLOAD_TOO_LARGE",
                    "The request exceeds the upload limit.",
                    headers={
                        "X-Request-ID": request.state.request_id,
                        "Cache-Control": "no-store",
                        "X-Content-Type-Options": "nosniff",
                    },
                )
                return await response(scope, receive, send)
            if not message.get("more_body"):
                break
        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(chunks), "more_body": False}

        return await self.app(scope, replay, send)
