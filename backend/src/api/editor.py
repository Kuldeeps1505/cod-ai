from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator

from ..database import database
from ..errors import ApiError
from ..identity import now
from ..project_store import _allowed
from ..schemas import AssetId
from .accounts import User

router = APIRouter()


class Layer(BaseModel):
    id: AssetId
    type: Literal["text", "shape", "image"]
    x: int = Field(ge=-4096, le=4096)
    y: int = Field(ge=-4096, le=4096)
    width: int = Field(ge=1, le=4096)
    height: int = Field(ge=1, le=4096)
    color: str = Field(default="#ffffff", pattern=r"^#[0-9a-fA-F]{6}$")
    text: str = Field(default="", max_length=500)
    font_size: int = Field(default=48, ge=8, le=300)
    font: Literal["sans-serif", "serif", "monospace"] = "sans-serif"
    fit: Literal["cover", "contain"] = "cover"
    asset_id: AssetId | None = None
    rotation: float = Field(default=0, ge=-360, le=360, allow_inf_nan=False)
    opacity: float = Field(default=1, ge=0, le=1, allow_inf_nan=False)
    hidden: bool = False
    locked: bool = False

    @model_validator(mode="after")
    def check_asset(self):
        if (self.type == "image") != bool(self.asset_id):
            raise ValueError("Image layers require a private image asset.")
        return self


class DesignDocument(BaseModel):
    width: int = Field(ge=120, le=2160)
    height: int = Field(ge=120, le=2160)
    layers: list[Layer] = Field(default_factory=list, max_length=24)

    @model_validator(mode="after")
    def unique_layers(self):
        if len({layer.id for layer in self.layers}) != len(self.layers):
            raise ValueError("Layer identifiers must be unique.")
        return self


class UpdateDocument(BaseModel):
    expected_revision: Annotated[int, Field(ge=0)]
    document: DesignDocument


@router.get("/projects/{project_id}/editor")
def load_editor(project_id: AssetId, user: User):
    with database() as db:
        project = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        # A document can reference images owned by its creator, so editable files are personal.
        if not _allowed(db, project, user, "edit") or project["workspace_id"]:
            raise ApiError(404, "NOT_FOUND", "Personal project not found.")
        current = db.execute(
            "SELECT state_json, revision FROM editor_documents WHERE project_id = ?", (project_id,)
        ).fetchone()
    return (
        {
            "document": DesignDocument.model_validate_json(current["state_json"]),
            "revision": current["revision"],
        }
        if current
        else {"document": DesignDocument(width=1080, height=1080), "revision": 0}
    )


@router.put("/projects/{project_id}/editor")
def save_editor(project_id: AssetId, payload: UpdateDocument, user: User):
    with database(write=True) as db:
        project = db.locked("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not _allowed(db, project, user, "edit") or project["workspace_id"]:
            raise ApiError(404, "NOT_FOUND", "Personal project not found.")
        for asset_id in {layer.asset_id for layer in payload.document.layers if layer.asset_id}:
            asset = db.execute(
                "SELECT mime_type FROM design_assets WHERE id = ? AND owner_id = ?", (asset_id, user.id)
            ).fetchone()
            if not asset or not asset["mime_type"].startswith("image/"):
                raise ApiError(404, "ASSET_NOT_FOUND", "Editor image asset not found.")
        previous = db.execute(
            "SELECT revision FROM editor_documents WHERE project_id = ?", (project_id,)
        ).fetchone()
        revision = previous["revision"] if previous else 0
        if revision != payload.expected_revision:
            raise ApiError(
                409, "DOCUMENT_CHANGED", "This design was changed in another session. Reload it first."
            )
        db.execute(
            """INSERT INTO editor_documents VALUES (?, ?, ?, ?)
                   ON CONFLICT (project_id) DO UPDATE SET state_json = excluded.state_json,
                   revision = excluded.revision, updated_at = excluded.updated_at""",
            (project_id, payload.document.model_dump_json(), revision + 1, now()),
        )
    return {"revision": revision + 1}
