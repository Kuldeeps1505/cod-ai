import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from .database import Connection
from .identity import now

_current: ContextVar[list[tuple] | None] = ContextVar("ai_usage", default=None)


@contextmanager
def provider_usage() -> Iterator[list[tuple]]:
    records: list[tuple] = []
    token = _current.set(records)
    try:
        yield records
    finally:
        _current.reset(token)


def record(operation: str, provider: str, model: str, parameters: dict, seconds: float, outcome: str):
    if (records := _current.get()) is not None:
        records.append(
            (
                uuid.uuid4().hex,
                operation,
                provider,
                model,
                json.dumps(parameters),
                round(seconds * 1000),
                outcome,
                now(),
            )
        )


def save(db: Connection, job_id: str, records: list[tuple]) -> None:
    for key, *values in records:
        db.execute("INSERT INTO ai_usage_records VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (key, job_id, *values))
