import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import Any, Generator

from PIL import Image, UnidentifiedImageError

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 60_000_000
IMAGE_FORMATS = {
    "PNG": ("image/png", ".png"),
    "JPEG": ("image/jpeg", ".jpg"),
    "WEBP": ("image/webp", ".webp"),
}


class ProjectDatabaseUnavailable(RuntimeError):
    pass


def upload_directory() -> str:
    return os.getenv(
        "CODAI_UPLOAD_DIR",
        os.path.join(os.path.dirname(__file__), "..", "uploads"),
    )


class _ConnectionAdapter:
    def __init__(self, connection: Any, sqlite_mode: bool) -> None:
        self.connection = connection
        self.sqlite_mode = sqlite_mode

    def execute(self, query: str, parameters: tuple[Any, ...] = ()) -> Any:
        if not self.sqlite_mode:
            query = query.replace("?", "%s")
        return self.connection.execute(query, parameters)

    def executescript(self, script: str) -> None:
        if self.sqlite_mode:
            self.connection.executescript(script)
            return
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)


def _connect() -> tuple[Any, bool]:
    sqlite_path = os.getenv("CODAI_PROJECT_DB")
    if sqlite_path:
        path = os.path.abspath(sqlite_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        connection = sqlite3.connect(path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection, True

    database_url = os.getenv("DATABASE_URL") or os.getenv("POSTRE_SQL")
    if not database_url:
        raise ProjectDatabaseUnavailable(
            "PostgreSQL is not configured. Set DATABASE_URL (or the legacy POSTRE_SQL variable)."
        )
    if not database_url.startswith(("postgresql://", "postgres://")):
        raise ProjectDatabaseUnavailable("DATABASE_URL must use the PostgreSQL postgresql:// scheme.")

    import psycopg
    from psycopg.rows import dict_row

    try:
        connection = psycopg.connect(database_url, connect_timeout=10, row_factory=dict_row)
    except psycopg.OperationalError as exc:
        raise ProjectDatabaseUnavailable("Could not connect to PostgreSQL.") from exc
    return connection, False


@contextmanager
def _database() -> Generator[_ConnectionAdapter, None, None]:
    raw_connection, sqlite_mode = _connect()
    connection = _ConnectionAdapter(raw_connection, sqlite_mode)
    try:
        with raw_connection:
            yield connection
    finally:
        raw_connection.close()


def _initialize(connection: _ConnectionAdapter) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            token_hash TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            brief_json TEXT NOT NULL,
            current_version INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS project_versions (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            version_number INTEGER NOT NULL,
            label TEXT NOT NULL,
            change_notes TEXT NOT NULL,
            filename TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            review_json TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(project_id, version_number)
        );
        CREATE TABLE IF NOT EXISTS version_generations (
            version_id TEXT PRIMARY KEY REFERENCES project_versions(id) ON DELETE CASCADE,
            source_version_id TEXT NOT NULL REFERENCES project_versions(id) ON DELETE CASCADE,
            asset_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS review_links (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            version_id TEXT NOT NULL REFERENCES project_versions(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            revoked_at TEXT
        );
        CREATE TABLE IF NOT EXISTS reviewer_feedback (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            version_id TEXT NOT NULL REFERENCES project_versions(id) ON DELETE CASCADE,
            review_link_id TEXT NOT NULL REFERENCES review_links(id) ON DELETE CASCADE,
            reviewer_name TEXT NOT NULL,
            clarity INTEGER NOT NULL CHECK(clarity BETWEEN 1 AND 5),
            usability INTEGER NOT NULL CHECK(usability BETWEEN 1 AND 5),
            requirement_fit INTEGER NOT NULL CHECK(requirement_fit BETWEEN 1 AND 5),
            visual_appeal INTEGER NOT NULL CHECK(visual_appeal BETWEEN 1 AND 5),
            comment TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS revision_items (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            version_id TEXT NOT NULL REFERENCES project_versions(id) ON DELETE CASCADE,
            source_type TEXT NOT NULL,
            source_id TEXT NOT NULL,
            instruction TEXT NOT NULL,
            reason TEXT NOT NULL,
            decision TEXT NOT NULL DEFAULT 'pending',
            final_instruction TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(project_id, version_id, source_type, source_id)
        );
        CREATE INDEX IF NOT EXISTS idx_review_feedback_link_created
            ON reviewer_feedback(review_link_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_review_feedback_project_version
            ON reviewer_feedback(project_id, version_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_revision_items_project_created
            ON revision_items(project_id, created_at);
        """
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _one_hour_ago() -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()


def _project_dict(row: Any, include_token: bool = False, token: str | None = None) -> dict[str, Any]:
    result = {
        "id": row["id"],
        "title": row["title"],
        "category": row["category"],
        "brief": json.loads(row["brief_json"]),
        "current_version": row["current_version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_token:
        result["access_token"] = token
    return result


def create_project(title: str, category: str, brief: dict[str, Any]) -> dict[str, Any]:
    project_id = uuid.uuid4().hex
    token = secrets.token_urlsafe(32)
    now = _now()
    with _database() as connection:
        _initialize(connection)
        connection.execute(
            """INSERT INTO projects
            (id, token_hash, title, category, brief_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                project_id,
                hashlib.sha256(token.encode()).hexdigest(),
                title,
                category,
                json.dumps(brief),
                now,
                now,
            ),
        )
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _project_dict(row, include_token=True, token=token)


def get_project(project_id: str, token: str) -> dict[str, Any] | None:
    with _database() as connection:
        _initialize(connection)
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None or not hmac.compare_digest(
            row["token_hash"], hashlib.sha256(token.encode()).hexdigest()
        ):
            return None
        project = _project_dict(row)
        versions = connection.execute(
            """SELECT v.id, v.version_number, v.label, v.change_notes, v.original_filename,
            v.mime_type, v.size_bytes, v.review_json, v.created_at, g.source_version_id, g.asset_json
            FROM project_versions v LEFT JOIN version_generations g ON g.version_id = v.id
            WHERE v.project_id = ? ORDER BY v.version_number DESC""",
            (project_id,),
        ).fetchall()
        feedback_rows = connection.execute(
            """SELECT id, version_id, reviewer_name, clarity, usability,
            requirement_fit, visual_appeal, comment, created_at
            FROM reviewer_feedback WHERE project_id = ? ORDER BY created_at DESC""",
            (project_id,),
        ).fetchall()
        share_rows = connection.execute(
            """SELECT version_id, id, created_at FROM review_links
            WHERE project_id = ? AND revoked_at IS NULL ORDER BY created_at DESC""",
            (project_id,),
        ).fetchall()
    feedback_by_version: dict[str, list[dict[str, Any]]] = {}
    for feedback in feedback_rows:
        feedback_by_version.setdefault(feedback["version_id"], []).append({
            "id": feedback["id"],
            "reviewer_name": feedback["reviewer_name"],
            "clarity": feedback["clarity"],
            "usability": feedback["usability"],
            "requirement_fit": feedback["requirement_fit"],
            "visual_appeal": feedback["visual_appeal"],
            "comment": feedback["comment"],
            "created_at": feedback["created_at"],
        })
    active_shares = {row["version_id"]: row for row in share_rows}
    project["versions"] = [
        {
            "id": version["id"],
            "version_number": version["version_number"],
            "label": version["label"],
            "change_notes": version["change_notes"],
            "original_filename": version["original_filename"],
            "mime_type": version["mime_type"],
            "size_bytes": version["size_bytes"],
            "source_version_id": version["source_version_id"],
            "generation": json.loads(version["asset_json"]) if version["asset_json"] else None,
            "review": json.loads(version["review_json"]) if version["review_json"] else None,
            "feedback": feedback_by_version.get(version["id"], []),
            "active_review_link": (
                {"id": active_shares[version["id"]]["id"], "created_at": active_shares[version["id"]]["created_at"]}
                if version["id"] in active_shares else None
            ),
            "created_at": version["created_at"],
        }
        for version in versions
    ]
    return project


def update_project(
    project_id: str,
    token: str,
    title: str,
    category: str,
    brief: dict[str, Any],
) -> dict[str, Any] | None:
    with _database() as connection:
        _initialize(connection)
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None or not hmac.compare_digest(
            row["token_hash"], hashlib.sha256(token.encode()).hexdigest()
        ):
            return None
        connection.execute(
            "UPDATE projects SET title = ?, category = ?, brief_json = ?, updated_at = ? WHERE id = ?",
            (title, category, json.dumps(brief), _now(), project_id),
        )
        updated = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _project_dict(updated)


def delete_project(project_id: str, token: str) -> bool:
    with _database() as connection:
        _initialize(connection)
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None or not hmac.compare_digest(
            row["token_hash"], hashlib.sha256(token.encode()).hexdigest()
        ):
            return False
        filenames = connection.execute(
            "SELECT filename FROM project_versions WHERE project_id = ?", (project_id,)
        ).fetchall()
        connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    for item in filenames:
        path = Path(upload_directory()) / item["filename"]
        try:
            path.unlink(missing_ok=True)
        except OSError:
            raise
    return True


def validate_image(image_bytes: bytes) -> tuple[str, str]:
    if not image_bytes:
        raise ValueError("Choose a non-empty image to upload.")
    if len(image_bytes) > MAX_UPLOAD_BYTES:
        raise OverflowError("Design images must be 10 MB or smaller.")
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image_format = image.format
            width, height = image.size
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError("Upload a valid PNG, JPEG, or WebP design image.") from exc
    if image_format not in IMAGE_FORMATS:
        raise ValueError("Only PNG, JPEG, and WebP design images are supported.")
    if width * height > MAX_IMAGE_PIXELS:
        raise OverflowError("Design images must have 60 megapixels or fewer.")
    mime_type, extension = IMAGE_FORMATS[image_format]
    return mime_type, extension


def add_version(
    project_id: str,
    token: str,
    image_bytes: bytes,
    original_filename: str,
    label: str,
    change_notes: str,
    *,
    source_version_id: str | None = None,
    generation: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if (source_version_id is None) != (generation is None):
        raise ValueError("Generated designs need a source version and asset metadata.")
    if get_project(project_id, token) is None:
        return None
    mime_type, extension = validate_image(image_bytes)
    directory = Path(upload_directory()).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{extension}"
    image_path = directory / filename
    version_id = uuid.uuid4().hex
    try:
        image_path.write_bytes(image_bytes)
        with _database() as connection:
            _initialize(connection)
            # Serialize version numbering for uploads and provider revisions.
            connection.execute("UPDATE projects SET updated_at = updated_at WHERE id = ?", (project_id,))
            project = connection.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            if project is None or not hmac.compare_digest(
                project["token_hash"], hashlib.sha256(token.encode()).hexdigest()
            ):
                image_path.unlink(missing_ok=True)
                return None
            if source_version_id and connection.execute(
                "SELECT id FROM project_versions WHERE project_id = ? AND id = ?", (project_id, source_version_id)
            ).fetchone() is None:
                image_path.unlink(missing_ok=True)
                return None
            version_number = connection.execute(
                """SELECT COALESCE(MAX(version_number), 0) + 1 AS next_version
                FROM project_versions WHERE project_id = ?""",
                (project_id,),
            ).fetchone()["next_version"]
            created_at = _now()
            connection.execute(
                """INSERT INTO project_versions
                (id, project_id, version_number, label, change_notes, filename,
                original_filename, mime_type, size_bytes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    version_id,
                    project_id,
                    version_number,
                    label,
                    change_notes,
                    filename,
                    Path(original_filename).name[:255],
                    mime_type,
                    len(image_bytes),
                    created_at,
                ),
            )
            if source_version_id:
                connection.execute(
                    "INSERT INTO version_generations (version_id, source_version_id, asset_json) VALUES (?, ?, ?)",
                    (version_id, source_version_id, json.dumps(generation)),
                )
            connection.execute(
                "UPDATE projects SET current_version = ?, updated_at = ? WHERE id = ?",
                (version_number, created_at, project_id),
            )
    except Exception:
        image_path.unlink(missing_ok=True)
        raise

    return {
        "id": version_id,
        "version_number": version_number,
        "label": label,
        "change_notes": change_notes,
        "original_filename": Path(original_filename).name[:255],
        "mime_type": mime_type,
        "size_bytes": len(image_bytes),
        "generation": generation,
        "source_version_id": source_version_id,
        "review": None,
        "created_at": created_at,
    }


def get_version_asset(project_id: str, version_id: str, token: str) -> tuple[str, str] | None:
    with _database() as connection:
        _initialize(connection)
        project = connection.execute(
            "SELECT token_hash FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        if project is None or not hmac.compare_digest(
            project["token_hash"], hashlib.sha256(token.encode()).hexdigest()
        ):
            return None
        version = connection.execute(
            "SELECT filename, mime_type FROM project_versions WHERE id = ? AND project_id = ?",
            (version_id, project_id),
        ).fetchone()
    if version is None:
        return None
    asset_path = (Path(upload_directory()).resolve() / version["filename"]).resolve()
    if asset_path.parent != Path(upload_directory()).resolve() or not asset_path.is_file():
        return None
    return str(asset_path), version["mime_type"]


def save_version_review(
    project_id: str,
    version_id: str,
    token: str,
    review: dict[str, Any],
) -> bool:
    with _database() as connection:
        _initialize(connection)
        project = connection.execute(
            "SELECT token_hash FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        if project is None or not hmac.compare_digest(
            project["token_hash"], hashlib.sha256(token.encode()).hexdigest()
        ):
            return False
        cursor = connection.execute(
            """UPDATE project_versions SET review_json = ?
            WHERE id = ? AND project_id = ?""",
            (json.dumps(review), version_id, project_id),
        )
        return cursor.rowcount == 1


def create_review_link(
    project_id: str, version_id: str, owner_token: str
) -> dict[str, str] | None:
    link_id = uuid.uuid4().hex
    token = secrets.token_urlsafe(32)
    now = _now()
    with _database() as connection:
        _initialize(connection)
        project = connection.execute("SELECT token_hash FROM projects WHERE id = ?", (project_id,)).fetchone()
        if project is None or not hmac.compare_digest(
            project["token_hash"], hashlib.sha256(owner_token.encode()).hexdigest()
        ):
            return None
        version = connection.execute(
            "SELECT id FROM project_versions WHERE project_id = ? AND id = ?",
            (project_id, version_id),
        ).fetchone()
        if version is None:
            return None
        connection.execute(
            "UPDATE review_links SET revoked_at = ? WHERE project_id = ? AND version_id = ? AND revoked_at IS NULL",
            (now, project_id, version_id),
        )
        connection.execute(
            """INSERT INTO review_links (id, project_id, version_id, token_hash, created_at)
            VALUES (?, ?, ?, ?, ?)""",
            (link_id, project_id, version_id, hashlib.sha256(token.encode()).hexdigest(), now),
        )
    return {"id": link_id, "token": token, "created_at": now}


def revoke_review_link(project_id: str, link_id: str, owner_token: str) -> bool | None:
    now = _now()
    with _database() as connection:
        _initialize(connection)
        project = connection.execute("SELECT token_hash FROM projects WHERE id = ?", (project_id,)).fetchone()
        if project is None or not hmac.compare_digest(
            project["token_hash"], hashlib.sha256(owner_token.encode()).hexdigest()
        ):
            return None
        cursor = connection.execute(
            """UPDATE review_links SET revoked_at = ?
            WHERE id = ? AND project_id = ? AND revoked_at IS NULL""",
            (now, link_id, project_id),
        )
        return cursor.rowcount == 1


def get_shared_review(token: str) -> dict[str, Any] | None:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with _database() as connection:
        _initialize(connection)
        row = connection.execute(
            """SELECT p.title, p.category, v.id AS version_id, v.version_number,
            v.label, v.review_json, v.filename, v.mime_type, l.id AS link_id, g.asset_json
            FROM review_links l JOIN projects p ON p.id = l.project_id
            JOIN project_versions v ON v.id = l.version_id
            LEFT JOIN version_generations g ON g.version_id = v.id
            WHERE l.token_hash = ? AND l.revoked_at IS NULL""",
            (token_hash,),
        ).fetchone()
    if row is None:
        return None
    asset_path = (Path(upload_directory()).resolve() / row["filename"]).resolve()
    if asset_path.parent != Path(upload_directory()).resolve() or not asset_path.is_file():
        return None
    return {
        "project_title": row["title"],
        "category": row["category"],
        "version_id": row["version_id"],
        "version_number": row["version_number"],
        "label": row["label"],
        "review": json.loads(row["review_json"]) if row["review_json"] else None,
        "generation": json.loads(row["asset_json"]) if row["asset_json"] else None,
        "image_path": str(asset_path),
        "mime_type": row["mime_type"],
        "link_id": row["link_id"],
    }


def add_reviewer_feedback(
    token: str,
    feedback: dict[str, Any],
) -> str:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    feedback_id = uuid.uuid4().hex
    now = _now()
    with _database() as connection:
        _initialize(connection)
        link = connection.execute(
            """SELECT id, project_id, version_id FROM review_links
            WHERE token_hash = ? AND revoked_at IS NULL""",
            (token_hash,),
        ).fetchone()
        if link is None:
            raise LookupError("Review link is invalid or has been revoked.")
        recent_count = connection.execute(
            """SELECT COUNT(*) AS feedback_count FROM reviewer_feedback
            WHERE review_link_id = ? AND created_at >= ?""",
            (link["id"], _one_hour_ago()),
        ).fetchone()
        recent_count = recent_count["feedback_count"]
        if recent_count >= 20:
            raise OverflowError("This review link has reached its hourly feedback limit.")
        connection.execute(
            """INSERT INTO reviewer_feedback
            (id, project_id, version_id, review_link_id, reviewer_name, clarity,
            usability, requirement_fit, visual_appeal, comment, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                feedback_id,
                link["project_id"],
                link["version_id"],
                link["id"],
                feedback.get("reviewer_name", "").strip(),
                feedback["clarity"],
                feedback["usability"],
                feedback["requirement_fit"],
                feedback["visual_appeal"],
                feedback.get("comment", "").strip(),
                now,
            ),
        )
    return feedback_id


def list_revision_items(project_id: str, owner_token: str) -> list[dict[str, Any]] | None:
    with _database() as connection:
        _initialize(connection)
        project = connection.execute("SELECT token_hash FROM projects WHERE id = ?", (project_id,)).fetchone()
        if project is None or not hmac.compare_digest(
            project["token_hash"], hashlib.sha256(owner_token.encode()).hexdigest()
        ):
            return None
        rows = connection.execute(
            """SELECT id, version_id, source_type, source_id, instruction, reason,
            decision, final_instruction, created_at, updated_at
            FROM revision_items WHERE project_id = ? ORDER BY created_at DESC""",
            (project_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def add_revision_item(
    project_id: str,
    owner_token: str,
    version_id: str,
    source_type: str,
    source_id: str,
    instruction: str,
    reason: str,
) -> dict[str, Any] | None:
    item_id = uuid.uuid4().hex
    now = _now()
    with _database() as connection:
        _initialize(connection)
        project = connection.execute("SELECT token_hash FROM projects WHERE id = ?", (project_id,)).fetchone()
        if project is None or not hmac.compare_digest(
            project["token_hash"], hashlib.sha256(owner_token.encode()).hexdigest()
        ):
            return None
        version = connection.execute(
            "SELECT id FROM project_versions WHERE id = ? AND project_id = ?",
            (version_id, project_id),
        ).fetchone()
        if version is None:
            return None
        connection.execute(
            """INSERT INTO revision_items
            (id, project_id, version_id, source_type, source_id, instruction, reason,
            decision, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            ON CONFLICT(project_id, version_id, source_type, source_id) DO NOTHING""",
            (item_id, project_id, version_id, source_type, source_id, instruction.strip(), reason.strip(), now, now),
        )
        row = connection.execute(
            """SELECT id, version_id, source_type, source_id, instruction, reason,
            decision, final_instruction, created_at, updated_at FROM revision_items
            WHERE project_id = ? AND version_id = ? AND source_type = ? AND source_id = ?""",
            (project_id, version_id, source_type, source_id),
        ).fetchone()
    return dict(row)


def seed_revision_items(project_id: str, owner_token: str) -> list[dict[str, Any]] | None:
    project = get_project(project_id, owner_token)
    if project is None:
        return None
    for version in project["versions"]:
        if version["review"]:
            for suggestion in version["review"].get("feedback", []):
                suggestion_id = hashlib.sha256(
                    f"{suggestion['suggestion']}\0{suggestion['reason']}".encode()
                ).hexdigest()
                add_revision_item(
                    project_id,
                    owner_token,
                    version["id"],
                    "ai_suggestion",
                    suggestion_id,
                    suggestion["suggestion"],
                    suggestion["reason"],
                )
        for feedback in version["feedback"]:
            if feedback["comment"]:
                add_revision_item(
                    project_id,
                    owner_token,
                    version["id"],
                    "reviewer_feedback",
                    feedback["id"],
                    feedback["comment"],
                    f"Reviewer feedback; requirement fit {feedback['requirement_fit']}/5, usability {feedback['usability']}/5.",
                )
    return list_revision_items(project_id, owner_token)


def decide_revision_item(
    project_id: str,
    item_id: str,
    owner_token: str,
    decision: str,
    instruction: str,
) -> dict[str, Any] | None:
    with _database() as connection:
        _initialize(connection)
        project = connection.execute("SELECT token_hash FROM projects WHERE id = ?", (project_id,)).fetchone()
        if project is None or not hmac.compare_digest(
            project["token_hash"], hashlib.sha256(owner_token.encode()).hexdigest()
        ):
            return None
        cursor = connection.execute(
            """UPDATE revision_items SET decision = ?, final_instruction = ?, updated_at = ?
            WHERE id = ? AND project_id = ?""",
            (decision, instruction.strip() if decision == "accepted" else "", _now(), item_id, project_id),
        )
        if cursor.rowcount != 1:
            return None
        row = connection.execute(
            """SELECT id, version_id, source_type, source_id, instruction, reason,
            decision, final_instruction, created_at, updated_at FROM revision_items WHERE id = ?""",
            (item_id,),
        ).fetchone()
    return dict(row)
