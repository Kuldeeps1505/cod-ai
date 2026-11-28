import logging

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ApiError(HTTPException):
    def __init__(self, status: int, code: str, message: str, *, retryable: bool = False, headers=None):
        super().__init__(status, message, headers)
        self.code = code
        self.retryable = retryable


def error_response(request: Request, status: int, code: str, message: str, retryable=False, headers=None):
    return JSONResponse(
        status_code=status,
        headers=headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": getattr(request.state, "request_id", None),
                "retryable": retryable,
            }
        },
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = getattr(
            exc,
            "code",
            {
                400: "BAD_REQUEST",
                401: "AUTHENTICATION_REQUIRED",
                403: "FORBIDDEN",
                404: "NOT_FOUND",
                409: "CONFLICT",
                413: "PAYLOAD_TOO_LARGE",
                415: "UNSUPPORTED_MEDIA_TYPE",
                422: "INVALID_REQUEST",
                429: "RATE_LIMITED",
            }.get(exc.status_code, "REQUEST_FAILED"),
        )
        message = exc.detail if isinstance(exc.detail, str) else "The request could not be processed."
        if exc.status_code >= 500 and not isinstance(exc, ApiError):
            message = "The request could not be completed."
        return error_response(
            request,
            exc.status_code,
            code,
            message,
            getattr(exc, "retryable", exc.status_code == 429),
            exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        # Validation error values can contain credentials or user content.
        return error_response(request, 422, "INVALID_REQUEST", "Check the request fields and try again.")

    @app.exception_handler(psycopg.OperationalError)
    @app.exception_handler(PoolTimeout)
    async def database_unavailable(request: Request, exc: Exception):
        logger.warning(
            "database_unavailable request_id=%s type=%s", request.state.request_id, type(exc).__name__
        )
        return error_response(
            request, 503, "DATABASE_UNAVAILABLE", "The database is temporarily unavailable.", True
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        logger.error("unhandled_error request_id=%s type=%s", request.state.request_id, type(exc).__name__)
        return error_response(request, 500, "INTERNAL_ERROR", "The request could not be completed.")
