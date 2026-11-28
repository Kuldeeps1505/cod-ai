import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Request

from .config import settings
from .database import Connection, database
from .errors import ApiError

COOKIE = "codai_session"
_hasher = PasswordHasher()
_dummy_hash = _hasher.hash(secrets.token_hex(32))

WORKSPACE_PERMISSIONS = {
    "read": {"owner", "administrator", "editor", "reviewer", "viewer"},
    "edit": {"owner", "administrator", "editor"},
    "review": {"owner", "administrator", "editor", "reviewer"},
    "admin": {"owner", "administrator"},
    "delete": {"owner", "administrator"},
}


@dataclass(frozen=True)
class Principal:
    id: str
    email: str
    display_name: str
    app_role: str
    session_hash: str

    def public(self) -> dict[str, str]:
        return {
            "id": self.id,
            "email": self.email,
            "display_name": self.display_name,
            "app_role": self.app_role,
        }


def now() -> str:
    return datetime.now(UTC).isoformat()


def expires(*, hours: float = 0, minutes: float = 0) -> str:
    return (datetime.now(UTC) + timedelta(hours=hours, minutes=minutes)).isoformat()


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def audit(connection: Connection, actor: str | None, action: str, resource: str | None = None) -> None:
    connection.execute(
        "INSERT INTO audit_events (id, user_id, action, resource_id, created_at) VALUES (?, ?, ?, ?, ?)",
        (uuid.uuid4().hex, actor, action, resource, now()),
    )


def register(email: str, password: str, display_name: str) -> None:
    encoded = _hasher.hash(password)
    user_id = uuid.uuid4().hex
    with database(write=True) as db:
        inserted = db.execute(
            """INSERT INTO users (id, email, password_hash, display_name, created_at)
            VALUES (?, ?, ?, ?, ?) ON CONFLICT (email) DO NOTHING""",
            (user_id, email, encoded, display_name, now()),
        )
        if inserted.rowcount != 1:
            raise ApiError(409, "REGISTRATION_CONFLICT", "The account could not be registered.")
        audit(db, user_id, "user.register")


def login(email: str, password: str, previous: str | None) -> str:
    with database() as db:
        row = db.execute("SELECT id, password_hash FROM users WHERE email = ?", (email,)).fetchone()
    encoded = row["password_hash"] if row else _dummy_hash
    try:
        _hasher.verify(encoded, password)
    except VerifyMismatchError as exc:
        raise ApiError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.") from exc
    if row is None:
        raise ApiError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")
    token = secrets.token_urlsafe(32)
    with database(write=True) as db:
        if _hasher.check_needs_rehash(encoded):
            db.execute(
                "UPDATE users SET password_hash = ? WHERE id = ? AND password_hash = ?",
                (_hasher.hash(password), row["id"], encoded),
            )
        if previous and len(previous) <= 128:
            db.execute("DELETE FROM user_sessions WHERE token_hash = ?", (digest(previous),))
        db.execute("DELETE FROM user_sessions WHERE user_id = ? AND expires_at <= ?", (row["id"], now()))
        db.execute(
            "INSERT INTO user_sessions VALUES (?, ?, ?)",
            (digest(token), row["id"], expires(hours=settings().session_hours)),
        )
        audit(db, row["id"], "session.login")
    return token


def require_user(request: Request) -> Principal:
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 128:
        raise ApiError(401, "AUTHENTICATION_REQUIRED", "Sign in to continue.")
    token_hash = digest(token)
    with database() as db:
        row = db.execute(
            """SELECT u.id, u.email, u.display_name, u.app_role FROM user_sessions s
            JOIN users u ON u.id = s.user_id WHERE s.token_hash = ? AND s.expires_at > ?""",
            (token_hash, now()),
        ).fetchone()
    if row is None:
        raise ApiError(401, "AUTHENTICATION_REQUIRED", "Sign in to continue.")
    return Principal(row["id"], row["email"], row["display_name"], row["app_role"], token_hash)


def workspace_role(db: Connection, workspace_id: str, user_id: str) -> str | None:
    row = db.execute(
        "SELECT role FROM workspace_members WHERE workspace_id = ? AND user_id = ?", (workspace_id, user_id)
    ).fetchone()
    return row["role"] if row else None
