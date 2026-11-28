import json
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints

from .. import brand_kits, project_store
from ..database import database
from ..errors import ApiError
from ..identity import audit, now
from ..schemas import AssetId
from .accounts import User

router = APIRouter()
Color = Annotated[str, Field(pattern=r"^#[A-Fa-f0-9]{6}$")]
Keyword = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class BrandKit(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    workspace_id: AssetId | None = None
    palette: list[Color] = Field(default_factory=list, max_length=12)
    typography: str = Field(default="", max_length=500)
    guidelines: str = Field(default="", max_length=2000)
    audience: str = Field(default="", max_length=500)
    preferred_styles: list[Keyword] = Field(default_factory=list, max_length=12)
    prohibited_elements: list[Keyword] = Field(default_factory=list, max_length=12)
    logo_asset_id: AssetId | None = None


class Annotation(BaseModel):
    x: float = Field(ge=0, le=1, allow_inf_nan=False)
    y: float = Field(ge=0, le=1, allow_inf_nan=False)
    comment: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Approval(BaseModel):
    decision: Literal["approved", "changes_requested"]


class Preference(BaseModel):
    preference: Literal["variant_a", "variant_b"]
    comment: str = Field(default="", max_length=1000)


@router.get("/brand-kits")
def list_brand_kits(user: User):
    return brand_kits.list_kits(user)


@router.post("/brand-kits", status_code=201)
def create_brand_kit(kit: BrandKit, user: User):
    return brand_kits.save_kit(
        user, kit.name, kit.workspace_id, kit.model_dump(exclude={"name", "workspace_id"})
    )


@router.put("/brand-kits/{kit_id}")
def update_brand_kit(kit_id: AssetId, kit: BrandKit, user: User):
    return brand_kits.save_kit(
        user, kit.name, kit.workspace_id, kit.model_dump(exclude={"name", "workspace_id"}), kit_id
    )


def _version(db, user, project_id, version_id, permission, lock=False):
    query = "SELECT * FROM projects WHERE id = ?"
    project = (db.locked if lock else db.execute)(query, (project_id,)).fetchone()
    found = (
        project_store._allowed(db, project, user, permission)
        and db.execute(
            "SELECT version_number FROM project_versions WHERE project_id = ? AND id = ?",
            (project_id, version_id),
        ).fetchone()
    )
    if not found:
        raise ApiError(404, "VERSION_NOT_FOUND", "Design version not found.")
    return found


@router.get("/projects/{project_id}/versions/{version_id}/collaboration")
def version_collaboration(project_id: AssetId, version_id: AssetId, user: User):
    with database() as db:
        _version(db, user, project_id, version_id, "read")
        annotations = db.execute(
            """SELECT a.id, a.x, a.y, a.comment, a.created_at, u.display_name
            FROM version_annotations a JOIN users u ON a.author_id = u.id WHERE a.version_id = ?
            ORDER BY a.created_at DESC LIMIT 100""",
            (version_id,),
        ).fetchall()
        approvals = db.execute(
            """SELECT a.decision, a.updated_at, u.display_name FROM version_approvals a
            JOIN users u ON a.reviewer_id = u.id WHERE a.version_id = ?""",
            (version_id,),
        ).fetchall()
    return {"annotations": [dict(row) for row in annotations], "approvals": [dict(row) for row in approvals]}


@router.post("/projects/{project_id}/versions/{version_id}/annotations", status_code=201)
def annotate_version(project_id: AssetId, version_id: AssetId, payload: Annotation, user: User):
    annotation = uuid.uuid4().hex
    with database(write=True) as db:
        _version(db, user, project_id, version_id, "review", lock=True)
        db.execute(
            "INSERT INTO version_annotations VALUES (?, ?, ?, ?, ?, ?, ?)",
            (annotation, version_id, user.id, payload.x, payload.y, payload.comment, now()),
        )
    return {"id": annotation}


@router.put("/projects/{project_id}/versions/{version_id}/approval")
def approve_version(project_id: AssetId, version_id: AssetId, payload: Approval, user: User):
    with database(write=True) as db:
        _version(db, user, project_id, version_id, "review", lock=True)
        db.execute(
            """INSERT INTO version_approvals VALUES (?, ?, ?, ?)
                   ON CONFLICT (version_id, reviewer_id) DO UPDATE SET
                   decision = excluded.decision, updated_at = excluded.updated_at""",
            (version_id, user.id, payload.decision, now()),
        )
        audit(db, user.id, "version." + payload.decision, version_id)
    return {"decision": payload.decision}


@router.post("/projects/{project_id}/versions/{version_id}/restore")
def restore_version(project_id: AssetId, version_id: AssetId, user: User):
    with database(write=True) as db:
        version = _version(db, user, project_id, version_id, "edit", lock=True)
        db.execute(
            "UPDATE projects SET current_version = ?, updated_at = ? WHERE id = ?",
            (version["version_number"], now(), project_id),
        )
        audit(db, user.id, "version.restore", version_id)
    return {"current_version": version["version_number"]}


@router.get("/variant-groups")
def list_variant_groups(user: User):
    with database() as db:
        rows = db.execute(
            """SELECT v.id, v.data_json, v.created_at, p.preference, p.comment FROM variant_groups v
            LEFT JOIN variant_preferences p ON p.group_id = v.id AND p.user_id = v.owner_id
            WHERE v.owner_id = ? ORDER BY v.created_at DESC LIMIT 50""",
            (user.id,),
        ).fetchall()
    return [
        {
            **{key: row[key] for key in ("id", "created_at", "preference", "comment")},
            **json.loads(row["data_json"]),
        }
        for row in rows
    ]


@router.put("/variant-groups/{group_id}/preference")
def prefer_variant(group_id: AssetId, payload: Preference, user: User):
    with database(write=True) as db:
        if not db.execute(
            "SELECT 1 FROM variant_groups WHERE id = ? AND owner_id = ?", (group_id, user.id)
        ).fetchone():
            raise ApiError(404, "NOT_FOUND", "Variant group not found.")
        db.execute(
            """INSERT INTO variant_preferences VALUES (?, ?, ?, ?, ?) ON CONFLICT (group_id, user_id)
                   DO UPDATE SET preference = excluded.preference, comment = excluded.comment,
                   updated_at = excluded.updated_at""",
            (group_id, user.id, payload.preference, payload.comment, now()),
        )
    return {"preference": payload.preference}


@router.get("/reviews-activity")
def review_activity(user: User):
    with database() as db:
        rows = db.execute(
            """SELECT f.id, f.created_at, f.reviewer_name, p.id AS project_id, p.title, v.version_number
            FROM reviewer_feedback f JOIN projects p ON p.id = f.project_id
            JOIN project_versions v ON v.id = f.version_id
            WHERE (p.workspace_id IS NULL AND p.owner_id = ?) OR EXISTS
              (SELECT 1 FROM workspace_members m WHERE m.workspace_id = p.workspace_id AND m.user_id = ?)
            ORDER BY f.created_at DESC LIMIT 20""",
            (user.id, user.id),
        ).fetchall()
    return [dict(row) for row in rows]
