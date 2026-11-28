import json

from .database import Connection, database
from .errors import ApiError


def _read(db: Connection, owner: str, scope: str, key: str, signature: str) -> dict | None:
    row = db.execute(
        """SELECT signature, response_json FROM workflow_replays
        WHERE owner_id = ? AND scope = ? AND request_key = ?""",
        (owner, scope, key),
    ).fetchone()
    if row and row["signature"] != signature:
        raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This request key was already used with different input.")
    return json.loads(row["response_json"]) if row and row["response_json"] is not None else None


def replay(owner: str, scope: str, key: str | None, signature: str) -> dict | None:
    if key:
        with database() as db:
            return _read(db, owner, scope, key, signature)
    return None


def claim(db: Connection, owner: str, scope: str, key: str | None, signature: str) -> dict | None:
    if not key:
        return None
    db.execute(
        """INSERT INTO workflow_replays (owner_id, scope, request_key, signature) VALUES (?, ?, ?, ?)
        ON CONFLICT (owner_id, scope, request_key) DO NOTHING""",
        (owner, scope, key, signature),
    )
    return _read(db, owner, scope, key, signature)


def save(db: Connection, owner: str, scope: str, key: str | None, result: dict) -> None:
    if key:
        db.execute(
            "UPDATE workflow_replays SET response_json = ? WHERE owner_id = ? AND scope = ? AND request_key = ?",
            (json.dumps(result), owner, scope, key),
        )
