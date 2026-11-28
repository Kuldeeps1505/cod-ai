import json
import uuid

from .assets import lookup
from .database import Connection, database
from .errors import ApiError
from .identity import WORKSPACE_PERMISSIONS, Principal, audit, now, workspace_role


def allowed(db: Connection, record, user: Principal, permission: str) -> bool:
    if record is None:
        return False
    if record["workspace_id"]:
        return workspace_role(db, record["workspace_id"], user.id) in WORKSPACE_PERMISSIONS[permission]
    return record["owner_id"] == user.id


def kit_in_project(db: Connection, identifier: str | None, workspace: str | None, user: Principal) -> None:
    if not identifier:
        return
    record = db.execute("SELECT * FROM brand_kits WHERE id = ?", (identifier,)).fetchone()
    if not allowed(db, record, user, "read") or record["workspace_id"] != workspace:
        raise ApiError(404, "BRAND_KIT_NOT_FOUND", "Brand kit not found.")


def serialize(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "workspace_id": row["workspace_id"],
        **json.loads(row["config_json"]),
    }


def list_kits(user: Principal):
    with database() as db:
        rows = db.execute(
            """SELECT k.* FROM brand_kits k WHERE (k.workspace_id IS NULL AND k.owner_id = ?) OR
            EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id = k.workspace_id AND m.user_id = ?)
            ORDER BY k.name, k.id LIMIT 100""",
            (user.id, user.id),
        ).fetchall()
    return [serialize(row) for row in rows]


def save_kit(user: Principal, label: str, workspace: str | None, fields: dict, identifier: str | None = None):
    if fields.get("logo_asset_id"):
        logo = lookup(user.id, fields["logo_asset_id"])
        if not logo.mime_type.startswith("image/"):
            raise ApiError(422, "INVALID_LOGO", "Choose an image for the logo.")
    with database(write=True) as db:
        row = (
            db.locked("SELECT * FROM brand_kits WHERE id = ?", (identifier,)).fetchone()
            if identifier
            else None
        )
        if identifier and (
            row is None or not allowed(db, row, user, "edit") or row["workspace_id"] != workspace
        ):
            raise ApiError(404, "BRAND_KIT_NOT_FOUND", "Brand kit not found.")
        if workspace and workspace_role(db, workspace, user.id) not in WORKSPACE_PERMISSIONS["edit"]:
            raise ApiError(404, "NOT_FOUND", "Workspace not found.")
        identifier = identifier or uuid.uuid4().hex
        timestamp = now()
        db.execute(
            """INSERT INTO brand_kits VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET
            name = excluded.name, config_json = excluded.config_json, updated_at = excluded.updated_at""",
            (identifier, user.id, workspace, label, json.dumps(fields), timestamp, timestamp),
        )
        audit(db, user.id, "brand_kit.save", identifier)
    return {"id": identifier, "name": label, "workspace_id": workspace, **fields}


def generation_context(kit_id: str, workspace: str | None, user: Principal) -> str:
    with database() as db:
        row = db.execute("SELECT * FROM brand_kits WHERE id = ?", (kit_id,)).fetchone()
        if not allowed(db, row, user, "read") or row["workspace_id"] != workspace:
            raise ApiError(404, "BRAND_KIT_NOT_FOUND", "Brand kit not found.")
    kit = serialize(row)
    sections = [
        kit["name"],
        "Palette " + ", ".join(kit["palette"]) if kit["palette"] else "",
        kit["typography"],
        kit["guidelines"],
        kit["audience"],
        ", ".join(kit["preferred_styles"]),
        "Avoid " + ", ".join(kit["prohibited_elements"]) if kit["prohibited_elements"] else "",
    ]
    return ". ".join(section for section in sections if section)[:500]


def project_context(project: dict, user: Principal) -> str | None:
    if not (kit_id := project.get("brand_kit_id")):
        return None
    return generation_context(kit_id, project.get("workspace_id"), user)
