import json
import os
import random
import uuid
from contextlib import nullcontext

from .database import Connection, database
from .errors import ApiError
from .identity import audit, digest, expires, now

QUEUES = {
    "generate": "generation",
    "refine": "generation",
    "ab_test": "generation",
    "trend": "generation",
    "project_revision": "generation",
    "batch": "batch",
    "review": "review",
    "project_review": "review",
    "remove_bg": "image_processing",
    "text_overlay": "image_processing",
    "platform_pack": "image_processing",
    "campaign": "image_processing",
    "drive_upload": "exports",
}
TERMINAL = {"COMPLETED", "FAILED", "CANCELLED"}
USER_LIMIT = int(os.getenv("JOBS_PER_USER", "4"))
QUEUE_LIMIT = int(os.getenv("JOBS_QUEUE_CAPACITY", "200"))
LEASE_MINUTES = 12
CONFLICTS = {
    "INVALID_JOB_STATE": "That operation is unavailable in the current job state.",
    "IDEMPOTENCY_CONFLICT": "This idempotency key was already used for different input.",
}


def _conflict(code: str) -> ApiError:
    return ApiError(409, code, CONFLICTS[code])


def _owned(db: Connection, owner: str, identifier: str, lock=False):
    query = "SELECT * FROM generation_jobs WHERE id = ? AND owner_id = ?"
    row = (db.locked if lock else db.execute)(query, (identifier, owner)).fetchone()
    if row is None:
        raise ApiError(404, "JOB_NOT_FOUND", "Job not found.")
    return row


def represent(row) -> dict:
    result = {
        key: row[key]
        for key in ("id", "kind", "state", "attempt", "max_attempts", "created_at", "updated_at")
    }
    if project_id := json.loads(row["payload_json"]).get("project_id"):
        result["project_id"] = project_id
    progress = row["progress_json"]
    if progress:
        result["progress"] = json.loads(progress)
    if row["error_code"]:
        result["error"] = {
            "code": row["error_code"],
            "message": row["error_message"],
            "retryable": row["state"] == "RETRYING",
        }
    return result


def _guard(db: Connection) -> None:
    db.locked("SELECT id FROM queue_guard WHERE id = ?", (1,)).fetchone()


def _capacity(db: Connection, owner_id: str) -> None:
    counts = db.execute(
        """SELECT COUNT(*) AS total, COUNT(CASE WHEN owner_id = ? THEN 1 END) AS user_count
        FROM generation_jobs WHERE state IN ('PENDING', 'QUEUED', 'PROCESSING', 'RETRYING')""",
        (owner_id,),
    ).fetchone()
    user_count, total = counts["user_count"], counts["total"]
    if user_count >= USER_LIMIT:
        raise ApiError(
            429,
            "USER_JOB_LIMIT",
            "Wait for one of your jobs to finish.",
            retryable=True,
            headers={"Retry-After": "10"},
        )
    if total >= QUEUE_LIMIT:
        raise ApiError(
            503, "QUEUE_FULL", "The job queue is at capacity.", retryable=True, headers={"Retry-After": "20"}
        )


def submit(
    owner: str,
    kind: str,
    payload: dict,
    key: str | None,
    request_id: str | None,
    *,
    transaction: Connection | None = None,
) -> dict:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    signature = digest(kind + ":" + encoded)
    identifier = uuid.uuid4().hex
    timestamp = now()
    with nullcontext(transaction) if transaction is not None else database(write=True) as db:
        _guard(db)
        if key:
            prior = db.execute(
                "SELECT * FROM generation_jobs WHERE owner_id = ? AND idempotency_key = ?", (owner, key)
            ).fetchone()
            if prior is not None:
                if prior["request_hash"] != signature:
                    raise _conflict("IDEMPOTENCY_CONFLICT")
                return represent(prior)
        _capacity(db, owner)
        db.execute(
            """INSERT INTO generation_jobs (id, owner_id, kind, state, payload_json, idempotency_key,
            request_hash, request_id, max_attempts, available_at, created_at, updated_at)
            VALUES (?, ?, ?, 'PENDING', ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                identifier,
                owner,
                kind,
                encoded,
                key,
                signature,
                request_id,
                1 if kind == "drive_upload" else 3,
                timestamp,
                timestamp,
                timestamp,
            ),
        )
        audit(db, owner, "job.submit", identifier)
        return represent(_owned(db, owner, identifier))


def read(owner: str, identifier: str) -> dict:
    with database() as db:
        return represent(_owned(db, owner, identifier))


def list_jobs(owner: str, after: str, limit: int, state: str = "") -> tuple[list[dict], str | None]:
    with database() as db:
        cursor = _owned(db, owner, after) if after else None
        timestamp = cursor["created_at"] if cursor else None
        rows = db.execute(
            """SELECT * FROM generation_jobs WHERE owner_id = ? AND (? = '' OR state = ?) AND (
                 CAST(? AS TEXT) IS NULL OR created_at < ? OR (created_at = ? AND id < ?)
               ) ORDER BY created_at DESC, id DESC LIMIT ?""",
            (owner, state, state, timestamp, timestamp, timestamp, after, limit + 1),
        ).fetchall()
    return [represent(row) for row in rows[:limit]], rows[limit - 1]["id"] if len(rows) > limit else None


def result(owner: str, identifier: str) -> dict:
    with database() as db:
        row = _owned(db, owner, identifier)
        if row["state"] != "COMPLETED":
            raise _conflict("INVALID_JOB_STATE")
        return json.loads(row["result_json"])


def cancel(owner: str, identifier: str) -> dict:
    with database(write=True) as db:
        row = _owned(db, owner, identifier, lock=True)
        if row["state"] not in {"PENDING", "QUEUED", "RETRYING"}:
            raise _conflict("INVALID_JOB_STATE")
        db.execute(
            "UPDATE generation_jobs SET state = 'CANCELLED', updated_at = ? WHERE id = ?", (now(), identifier)
        )
        audit(db, owner, "job.cancel", identifier)
        return represent(_owned(db, owner, identifier))


def requeue(owner: str, identifier: str) -> dict:
    with database(write=True) as db:
        _guard(db)
        row = _owned(db, owner, identifier, lock=True)
        if row["state"] != "FAILED":
            raise _conflict("INVALID_JOB_STATE")
        _capacity(db, owner)
        timestamp = now()
        db.execute(
            """UPDATE generation_jobs SET state = 'PENDING', max_attempts = attempt + ?,
            available_at = ?, updated_at = ?, last_dispatch = NULL, error_code = NULL, error_message = NULL,
            progress_json = NULL WHERE id = ?""",
            (1 if row["kind"] == "drive_upload" else 3, timestamp, timestamp, identifier),
        )
        audit(db, owner, "job.retry", identifier)
        return represent(_owned(db, owner, identifier))


def reserve_dispatch(identifier: str | None = None) -> list[tuple[str, str]]:
    """Claim ready outbox rows briefly. A missed send is picked up after 30 seconds."""
    with database(write=True) as db:
        _guard(db)
        timestamp = now()
        sql = """SELECT id, kind FROM generation_jobs WHERE state IN ('PENDING','QUEUED','RETRYING')
                  AND available_at <= ? AND (last_dispatch IS NULL OR last_dispatch < ?)"""
        args: tuple[str, ...] = (timestamp, expires(minutes=-0.5))
        if identifier:
            sql += " AND id = ?"
            args = (*args, identifier)
        rows = db.execute(sql + " ORDER BY available_at LIMIT 50", args).fetchall()
        for row in rows:
            db.execute(
                """UPDATE generation_jobs SET state = CASE WHEN state = 'PENDING' THEN 'QUEUED' ELSE state END,
                          last_dispatch = ?, updated_at = ?
                          WHERE id = ? AND state IN ('PENDING','QUEUED','RETRYING')""",
                (timestamp, timestamp, row["id"]),
            )
        return [(row["id"], row["kind"]) for row in rows]


def begin(identifier: str) -> dict | None:
    with database(write=True) as db:
        row = db.locked("SELECT * FROM generation_jobs WHERE id = ?", (identifier,)).fetchone()
        timestamp = now()
        if (
            row is None
            or row["state"] not in {"PENDING", "QUEUED", "RETRYING"}
            or row["available_at"] > timestamp
        ):
            return None
        token = uuid.uuid4().hex
        attempt = row["attempt"] + 1
        db.execute(
            """UPDATE generation_jobs SET state = 'PROCESSING', attempt = ?, lease_token = ?, lease_until = ?,
            updated_at = ?, error_code = NULL, error_message = NULL, progress_json = NULL WHERE id = ?""",
            (attempt, token, expires(minutes=LEASE_MINUTES), timestamp, identifier),
        )
        db.execute(
            "INSERT INTO job_attempts (job_id, attempt, started_at) VALUES (?, ?, ?)",
            (identifier, attempt, timestamp),
        )
        return {**dict(row), "attempt": attempt, "lease_token": token}


def _active(db: Connection, job: dict):
    return db.locked(
        """SELECT id FROM generation_jobs WHERE id = ? AND state = 'PROCESSING'
        AND lease_token = ? AND lease_until > ?""",
        (job["id"], job["lease_token"], now()),
    ).fetchone()


def progress(job: dict, progress_value: dict) -> None:
    with database(write=True) as db:
        db.execute(
            """UPDATE generation_jobs SET progress_json = ?, updated_at = ?
            WHERE id = ? AND state = 'PROCESSING' AND lease_token = ?""",
            (json.dumps(progress_value), now(), job["id"], job["lease_token"]),
        )


def complete(db: Connection, job: dict, output: dict) -> bool:
    if not _active(db, job):
        return False
    timestamp = now()
    db.execute(
        """UPDATE generation_jobs SET state = 'COMPLETED', result_json = ?, updated_at = ?,
        lease_until = NULL, lease_token = NULL WHERE id = ?""",
        (json.dumps(output), timestamp, job["id"]),
    )
    db.execute(
        "UPDATE job_attempts SET finished_at = ? WHERE job_id = ? AND attempt = ?",
        (timestamp, job["id"], job["attempt"]),
    )
    return True


def _failure(db: Connection, row: dict, code: str, message: str, retryable: bool, delay: float = 0):
    timestamp = now()
    retry = retryable and row["attempt"] < row["max_attempts"]
    backoff = max(delay, (2 ** min(row["attempt"], 7)) + random.SystemRandom().uniform(0, 3))
    db.execute(
        """UPDATE generation_jobs SET state = ?, error_code = ?, error_message = ?, updated_at = ?,
        available_at = ?, last_dispatch = NULL, lease_until = NULL, lease_token = NULL WHERE id = ?""",
        (
            "RETRYING" if retry else "FAILED",
            code,
            message,
            timestamp,
            expires(minutes=backoff / 60) if retry else timestamp,
            row["id"],
        ),
    )
    db.execute(
        "UPDATE job_attempts SET finished_at = ?, error_code = ? WHERE job_id = ? AND attempt = ?",
        (timestamp, code, row["id"], row["attempt"]),
    )


def fail(
    job: dict,
    code: str,
    message: str,
    retryable: bool,
    delay: float = 0,
    *,
    usage_records: list[tuple] | None = None,
) -> None:
    with database(write=True) as db:
        if _active(db, job):
            _failure(db, job, code, message, retryable, delay)
            if usage_records:
                from .usage import save

                save(db, job["id"], usage_records)


def recover() -> None:
    with database(write=True) as db:
        _guard(db)
        rows = db.execute(
            """SELECT * FROM generation_jobs WHERE state = 'PROCESSING' AND lease_until <= ?
            ORDER BY lease_until LIMIT 50""",
            (now(),),
        ).fetchall()
        for row in rows:
            current = db.locked(
                "SELECT id FROM generation_jobs WHERE id = ? AND state = 'PROCESSING' AND lease_until <= ?",
                (row["id"], now()),
            ).fetchone()
            if current:
                _failure(
                    db,
                    dict(row),
                    "WORKER_INTERRUPTED",
                    "The worker lost its execution lease.",
                    row["kind"] != "drive_upload",
                )
