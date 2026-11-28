import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import tempfile
import uuid
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

from . import brand_kits, object_storage
from .config import settings
from .database import Connection
from .database import database as _database
from .errors import ApiError
from .identity import WORKSPACE_PERMISSIONS, Principal, audit, digest, expires, workspace_role

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 60_000_000
IMAGE_FORMATS = {
    "PNG": ("image/png", ".png"),
    "JPEG": ("image/jpeg", ".jpg"),
    "WEBP": ("image/webp", ".webp"),
}


def upload_directory() -> str:
    return os.getenv(
        "CODAI_UPLOAD_DIR",
        os.path.join(os.path.dirname(__file__), "..", "uploads"),
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _review_cutoff() -> str:
    return (datetime.now(timezone.utc) - timedelta(days=settings().review_days)).isoformat()


def _one_hour_ago() -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()


def _project_dict(row: Any, include_token: bool = False, token: str | None = None) -> dict[str, Any]:
    result = {
        "id": row["id"],
        "title": row["title"],
        "category": row["category"],
        "brief": json.loads(row["brief_json"]),
        "current_version": row["current_version"],
        "workspace_id": row["workspace_id"],
        "brand_kit_id": row["brand_kit_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_token:
        result["access_token"] = token
    return result


def create_project(
    title: str,
    category: str,
    brief: dict[str, Any],
    user: Principal | None = None,
    workspace_id: str | None = None,
    brand_kit_id: str | None = None,
) -> dict[str, Any]:
    project_id = uuid.uuid4().hex
    token = secrets.token_urlsafe(32)
    now = _now()
    with _database(write=True) as connection:
        if workspace_id and (
            not user
            or workspace_role(
                connection,
                workspace_id,
                user.id,
            )
            not in WORKSPACE_PERMISSIONS["edit"]
        ):
            raise ApiError(404, "NOT_FOUND", "Workspace not found.")
        if user:
            brand_kits.kit_in_project(connection, brand_kit_id, workspace_id, user)
        connection.execute(
            """INSERT INTO projects
            (id, token_hash, title, category, brief_json, created_at, updated_at, owner_id, workspace_id, brand_kit_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                project_id,
                digest(token),
                title,
                category,
                json.dumps(brief),
                now,
                now,
                user.id if user else None,
                workspace_id,
                brand_kit_id,
            ),
        )
        if user:
            audit(connection, user.id, "project.create", project_id)
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _project_dict(row, include_token=user is None, token=token)


def _allowed(connection: Connection, project: Any, actor: Principal | str, permission: str) -> bool:
    if project is None:
        return False
    if isinstance(actor, str):
        # Internal legacy import and compatibility tooling only.
        return project["owner_id"] is None and hmac.compare_digest(project["token_hash"], digest(actor))
    if project["workspace_id"]:
        role = workspace_role(connection, project["workspace_id"], actor.id)
        return role in WORKSPACE_PERMISSIONS[permission]
    return project["owner_id"] == actor.id


def authorize_project(project_id: str, actor: Principal, permission: str) -> bool:
    with _database() as connection:
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return _allowed(connection, row, actor, permission)


def claim_project(project_id: str, token: str, actor: Principal) -> bool:
    with _database(write=True) as connection:
        project = connection.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, project, token, "admin"):
            return False
        connection.execute(
            "UPDATE projects SET owner_id = ?, token_hash = ?, updated_at = ? WHERE id = ?",
            (actor.id, digest(secrets.token_urlsafe(32)), _now(), project_id),
        )
        audit(connection, actor.id, "project.claim", project_id)
    return True


def list_projects(user: Principal, after: str, limit: int) -> list[dict[str, Any]]:
    with _database() as connection:
        rows = connection.execute(
            """SELECT p.*, (SELECT v.id FROM project_versions v
                WHERE v.project_id = p.id AND v.version_number = p.current_version) AS preview_version_id
                FROM projects p WHERE p.id > ? AND (
                (p.workspace_id IS NULL AND p.owner_id = ?) OR
                EXISTS (SELECT 1 FROM workspace_members m
                        WHERE m.workspace_id = p.workspace_id AND m.user_id = ?)
            ) ORDER BY p.id LIMIT ?""",
            (after, user.id, user.id, limit),
        ).fetchall()
    return [{**_project_dict(row), "preview_version_id": row["preview_version_id"]} for row in rows]


def get_project(project_id: str, token: Principal | str) -> dict[str, Any] | None:
    with _database() as connection:
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, row, token, "read"):
            return None
        project = _project_dict(row)
        versions = connection.execute(
            """SELECT id, version_number, label, change_notes, original_filename,
            mime_type, size_bytes, review_json, created_at
            FROM project_versions WHERE project_id = ? ORDER BY version_number DESC""",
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
            WHERE project_id = ? AND revoked_at IS NULL
              AND (expires_at > ? OR (expires_at IS NULL AND created_at > ?)) ORDER BY created_at DESC""",
            (project_id, _now(), _review_cutoff()),
        ).fetchall()
    feedback_by_version: dict[str, list[dict[str, Any]]] = {}
    for feedback in feedback_rows:
        feedback_by_version.setdefault(feedback["version_id"], []).append(
            {
                "id": feedback["id"],
                "reviewer_name": feedback["reviewer_name"],
                "clarity": feedback["clarity"],
                "usability": feedback["usability"],
                "requirement_fit": feedback["requirement_fit"],
                "visual_appeal": feedback["visual_appeal"],
                "comment": feedback["comment"],
                "created_at": feedback["created_at"],
            }
        )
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
            "review": json.loads(version["review_json"]) if version["review_json"] else None,
            "feedback": feedback_by_version.get(version["id"], []),
            "active_review_link": (
                {
                    "id": active_shares[version["id"]]["id"],
                    "created_at": active_shares[version["id"]]["created_at"],
                }
                if version["id"] in active_shares
                else None
            ),
            "created_at": version["created_at"],
        }
        for version in versions
    ]
    return project


def update_project(
    project_id: str,
    token: Principal | str,
    title: str,
    category: str,
    brief: dict[str, Any],
    brand_kit_id: str | None = None,
    change_brand_kit: bool = False,
) -> dict[str, Any] | None:
    with _database(write=True) as connection:
        row = connection.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, row, token, "edit"):
            return None
        if change_brand_kit and isinstance(token, Principal):
            brand_kits.kit_in_project(connection, brand_kit_id, row["workspace_id"], token)
        else:
            brand_kit_id = row["brand_kit_id"]
        connection.execute(
            "UPDATE projects SET title = ?, category = ?, brief_json = ?, brand_kit_id = ?, updated_at = ? WHERE id = ?",
            (title, category, json.dumps(brief), brand_kit_id, _now(), project_id),
        )
        updated = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _project_dict(updated)


def delete_project(project_id: str, token: Principal | str) -> bool:
    with _database(write=True) as connection:
        row = connection.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, row, token, "delete"):
            return False
        filenames = connection.execute(
            "SELECT filename FROM project_versions WHERE project_id = ?", (project_id,)
        ).fetchall()
        if isinstance(token, Principal):
            audit(connection, token.id, "project.delete", project_id)
        connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    for item in filenames:
        path = _stored_version_path(item["filename"])
        if path is not None:
            try:
                path.unlink(missing_ok=True)
                if object_storage.bucket():
                    object_storage.remove(f"versions/{path.name}", path)
            except Exception:
                logging.getLogger(__name__).warning("project_asset_cleanup_pending")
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
            if width * height > MAX_IMAGE_PIXELS or max(width, height) > 8192:
                raise OverflowError("Design images must fit the permitted dimensions.")
            image.verify()
        with Image.open(BytesIO(image_bytes)) as image:
            image.load()
    except (
        UnidentifiedImageError,
        SyntaxError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ValueError("Upload a valid PNG, JPEG, or WebP design image.") from exc
    if image_format not in IMAGE_FORMATS:
        raise ValueError("Only PNG, JPEG, and WebP design images are supported.")
    mime_type, extension = IMAGE_FORMATS[image_format]
    return mime_type, extension


def add_version(
    project_id: str,
    token: Principal | str,
    image_bytes: bytes,
    original_filename: str,
    label: str,
    change_notes: str,
) -> dict[str, Any] | None:
    if isinstance(token, Principal) and not authorize_project(project_id, token, "edit"):
        return None
    if isinstance(token, str) and get_project(project_id, token) is None:
        return None
    mime_type, extension = validate_image(image_bytes)
    directory = Path(upload_directory()).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{extension}"
    image_path = directory / filename
    if object_storage.bucket():
        with tempfile.TemporaryDirectory(prefix="codai-version-") as temporary:
            source = Path(temporary) / filename
            source.write_bytes(image_bytes)
            object_storage.put(f"versions/{filename}", source, mime_type, image_path)
    else:
        with image_path.open("xb") as output:
            output.write(image_bytes)
    version_id = uuid.uuid4().hex
    try:
        with _database(write=True) as connection:
            project = connection.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not _allowed(connection, project, token, "edit"):
                object_storage.remove(f"versions/{filename}", image_path)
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
            connection.execute(
                "UPDATE projects SET current_version = ?, updated_at = ? WHERE id = ?",
                (version_number, created_at, project_id),
            )
    except Exception:
        try:
            object_storage.remove(f"versions/{filename}", image_path)
        except Exception:
            logging.getLogger(__name__).warning("project_asset_cleanup_pending")
        raise

    return {
        "id": version_id,
        "version_number": version_number,
        "label": label,
        "change_notes": change_notes,
        "original_filename": Path(original_filename).name[:255],
        "mime_type": mime_type,
        "size_bytes": len(image_bytes),
        "review": None,
        "created_at": created_at,
    }


def _stored_version_path(filename: str) -> Path | None:
    directory = Path(upload_directory()).resolve()
    if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp)", filename):
        return None
    path = directory / filename
    if path.is_symlink() or path.resolve().parent != directory:
        return None
    if not object_storage.bucket() and not path.is_file():
        return None
    return path


def get_version_asset(project_id: str, version_id: str, token: Principal | str) -> tuple[str, str] | None:
    with _database() as connection:
        project = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, project, token, "read"):
            return None
        version = connection.execute(
            "SELECT filename, mime_type FROM project_versions WHERE id = ? AND project_id = ?",
            (version_id, project_id),
        ).fetchone()
    if version is None:
        return None
    asset_path = _stored_version_path(version["filename"])
    if asset_path is None:
        return None
    return str(asset_path), version["mime_type"]


def save_version_review(
    project_id: str,
    version_id: str,
    token: Principal | str,
    review: dict[str, Any],
    transaction: Connection | None = None,
) -> bool:
    with nullcontext(transaction) if transaction else _database(write=True) as connection:
        project = connection.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, project, token, "review"):
            return False
        cursor = connection.execute(
            """UPDATE project_versions SET review_json = ?
            WHERE id = ? AND project_id = ?""",
            (json.dumps(review), version_id, project_id),
        )
        return cursor.rowcount == 1


def create_review_link(
    project_id: str, version_id: str, owner_token: Principal | str
) -> dict[str, str] | None:
    link_id = uuid.uuid4().hex
    token = secrets.token_urlsafe(32)
    now = _now()
    with _database(write=True) as connection:
        project = connection.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, project, owner_token, "admin"):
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
            """INSERT INTO review_links (id, project_id, version_id, token_hash, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (link_id, project_id, version_id, digest(token), now, expires(hours=settings().review_days * 24)),
        )
    return {"id": link_id, "token": token, "created_at": now}


def revoke_review_link(project_id: str, link_id: str, owner_token: Principal | str) -> bool | None:
    now = _now()
    with _database(write=True) as connection:
        project = connection.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, project, owner_token, "admin"):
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
        row = connection.execute(
            """SELECT p.title, p.category, v.id AS version_id, v.version_number,
            v.label, v.review_json, v.filename, v.mime_type, l.id AS link_id
            FROM review_links l JOIN projects p ON p.id = l.project_id
            JOIN project_versions v ON v.id = l.version_id AND v.project_id = l.project_id
            WHERE l.token_hash = ? AND l.revoked_at IS NULL
              AND (l.expires_at > ? OR (l.expires_at IS NULL AND l.created_at > ?))""",
            (token_hash, _now(), _review_cutoff()),
        ).fetchone()
    if row is None:
        return None
    asset_path = _stored_version_path(row["filename"])
    if asset_path is None:
        return None
    return {
        "project_title": row["title"],
        "category": row["category"],
        "version_id": row["version_id"],
        "version_number": row["version_number"],
        "label": row["label"],
        "review": json.loads(row["review_json"]) if row["review_json"] else None,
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
    with _database(write=True) as connection:
        link = connection.locked(
            """SELECT id, project_id, version_id FROM review_links
            WHERE token_hash = ? AND revoked_at IS NULL
              AND (expires_at > ? OR (expires_at IS NULL AND created_at > ?))""",
            (token_hash, now, _review_cutoff()),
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


def list_revision_items(project_id: str, owner_token: Principal | str) -> list[dict[str, Any]] | None:
    with _database() as connection:
        project = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, project, owner_token, "read"):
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
    owner_token: Principal | str,
    version_id: str,
    source_type: str,
    source_id: str,
    instruction: str,
    reason: str,
) -> dict[str, Any] | None:
    item_id = uuid.uuid4().hex
    now = _now()
    with _database(write=True) as connection:
        project = connection.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, project, owner_token, "edit"):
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
            (
                item_id,
                project_id,
                version_id,
                source_type,
                source_id,
                instruction.strip(),
                reason.strip(),
                now,
                now,
            ),
        )
        row = connection.execute(
            """SELECT id, version_id, source_type, source_id, instruction, reason,
            decision, final_instruction, created_at, updated_at FROM revision_items
            WHERE project_id = ? AND version_id = ? AND source_type = ? AND source_id = ?""",
            (project_id, version_id, source_type, source_id),
        ).fetchone()
    return dict(row)


def seed_revision_items(project_id: str, owner_token: Principal | str) -> list[dict[str, Any]] | None:
    if isinstance(owner_token, Principal) and not authorize_project(project_id, owner_token, "edit"):
        return None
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
    owner_token: Principal | str,
    decision: str,
    instruction: str,
) -> dict[str, Any] | None:
    with _database(write=True) as connection:
        project = connection.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(connection, project, owner_token, "edit"):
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
