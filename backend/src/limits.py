import hashlib
import os
import threading
import time
from functools import lru_cache

from fastapi import Request
from redis import Redis
from redis.exceptions import RedisError

from .config import settings
from .errors import ApiError
from .telemetry import RATE_CHECKS

LIMITS = {
    "general": 180,
    "login": 10,
    "generation": 15,
    "review": 15,
    "batch": 3,
    "feedback": 20,
    "scrape": 10,
    "registration": 5,
}
_local: dict[str, int] = {}
_local_window = -1
_lock = threading.Lock()
_INCREMENT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return count
"""


@lru_cache
def redis_client() -> Redis | None:
    url = settings().redis_url
    return (
        Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2, max_connections=32) if url else None
    )


def rate_limit(scope: str, identity: str) -> None:
    global _local_window
    now = int(time.time())
    window = now // 60
    retry = 60 - now % 60
    subject = hashlib.sha256(identity.encode()).hexdigest()
    key = f"codai:rate:{scope}:{window}:{subject}"
    limit = int(os.getenv(f"RATE_LIMIT_{scope.upper()}", str(LIMITS[scope])))
    client = redis_client()
    if client is not None:
        try:
            count = int(client.eval(_INCREMENT, 1, key, retry + 1))
        except RedisError as exc:
            RATE_CHECKS.labels(scope, "unavailable").inc()
            raise ApiError(
                503, "RATE_LIMITER_UNAVAILABLE", "Rate limiting is temporarily unavailable.", retryable=True
            ) from exc
    else:
        with _lock:
            if _local_window != window:
                _local.clear()
                _local_window = window
            if len(_local) >= 10_000 and key not in _local:
                count = limit + 1
            else:
                count = _local[key] = _local.get(key, 0) + 1
    RATE_CHECKS.labels(scope, "denied" if count > limit else "allowed").inc()
    if count > limit:
        raise ApiError(
            429,
            "RATE_LIMITED",
            "Too many requests. Please try again shortly.",
            retryable=True,
            headers={"Retry-After": str(retry)},
        )


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
