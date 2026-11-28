from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import object_storage, project_store
from ..assets import lookup
from ..limits import client_ip, rate_limit
from ..schemas import ProjectCreate, ProjectUpdate, ReviewerFeedbackCreate, RevisionDecision, ShareLinkCreate
from .accounts import User
from .jobs import submit_operation

router = APIRouter()


class Claim(BaseModel):
    token: str = Field(min_length=16, max_length=128)


@router.post("/projects/{project_id}/claim")
def claim_project(project_id: str, payload: Claim, user: User):
    if not project_store.claim_project(project_id, payload.token, user):
        raise HTTPException(404, "Unclaimed project not found.")
    return {"claimed": True}


@router.get("/projects")
def list_projects(user: User, after: str = Query("", max_length=64), limit: int = Query(50, ge=1, le=100)):
    projects = project_store.list_projects(user, after, limit + 1)
    return {
        "items": projects[:limit],
        "next_cursor": projects[limit - 1]["id"] if len(projects) > limit else None,
    }


@router.post("/projects")
def create_project(request: ProjectCreate, user: User):
    if not request.title.strip():
        raise HTTPException(status_code=422, detail="Project title cannot be blank.")
    return project_store.create_project(
        request.title.strip(),
        request.category,
        request.brief.model_dump(),
        user,
        request.workspace_id,
        request.brand_kit_id,
    )


@router.get("/projects/{project_id}")
def read_project(
    project_id: str,
    user: User,
):
    project = project_store.get_project(project_id, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


@router.put("/projects/{project_id}")
def edit_project(
    project_id: str,
    request: ProjectUpdate,
    user: User,
):
    if not request.title.strip():
        raise HTTPException(status_code=422, detail="Project title cannot be blank.")
    project = project_store.update_project(
        project_id,
        user,
        request.title.strip(),
        request.category,
        request.brief.model_dump(),
        request.brand_kit_id,
        "brand_kit_id" in request.model_fields_set,
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


@router.delete("/projects/{project_id}")
def remove_project(
    project_id: str,
    user: User,
):
    if not project_store.delete_project(project_id, user):
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"deleted": True}


@router.post("/projects/{project_id}/versions")
def upload_project_version(
    project_id: str,
    user: User,
    file: UploadFile = File(...),
    label: str = Form(""),
    change_notes: str = Form(""),
):
    if len(label) > 120 or len(change_notes) > 2000:
        raise HTTPException(
            status_code=422, detail="Version labels are limited to 120 characters and notes to 2000."
        )
    image_bytes = file.file.read(project_store.MAX_UPLOAD_BYTES + 1)
    try:
        version = project_store.add_version(
            project_id,
            user,
            image_bytes,
            file.filename or "design",
            label.strip() or "Design version",
            change_notes.strip(),
        )
    except OverflowError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if version is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return version


class VersionFromAsset(BaseModel):
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    label: str = Field(default="Generated revision", max_length=120)
    change_notes: str = Field(default="", max_length=2000)


@router.post("/projects/{project_id}/versions/from-asset", status_code=201)
def create_version_from_asset(project_id: str, payload: VersionFromAsset, user: User):
    if not project_store.authorize_project(project_id, user, "edit"):
        raise HTTPException(404, "Project not found.")
    asset = lookup(user.id, payload.asset_id)
    if not asset.mime_type.startswith("image/") or asset.size > project_store.MAX_UPLOAD_BYTES:
        raise HTTPException(422, "Choose an image up to 10 MB.")
    with asset.open() as source:
        image = source.read(project_store.MAX_UPLOAD_BYTES + 1)
    try:
        version = project_store.add_version(
            project_id, user, image, asset.filename, payload.label, payload.change_notes
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(413, str(exc)) from exc
    if version is None:
        raise HTTPException(404, "Project not found.")
    return version


def _version_image(path: str, mime_type: str):
    try:
        source = object_storage.open_version(Path(path))
    except FileNotFoundError as exc:
        raise HTTPException(404, "Design version image not found.") from exc

    def content():
        with source:
            yield from iter(lambda: source.read(64 * 1024), b"")

    return StreamingResponse(
        content(),
        media_type=mime_type,
        headers={"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"},
    )


@router.get("/projects/{project_id}/versions/{version_id}/image")
def get_project_version_image(
    project_id: str,
    version_id: str,
    user: User,
):
    asset = project_store.get_version_asset(project_id, version_id, user)
    if asset is None:
        raise HTTPException(status_code=404, detail="Design version not found.")
    path, mime_type = asset
    return _version_image(path, mime_type)


@router.post("/projects/{project_id}/versions/{version_id}/review")
def review_project_version(project_id: str, version_id: str, user: User, request: Request):
    return submit_operation(
        "project_review", {"project_id": project_id, "version_id": version_id}, user, request
    )


@router.post("/projects/{project_id}/versions/{version_id}/regenerate")
def regenerate_project_version(project_id: str, version_id: str, user: User, request: Request):
    return submit_operation(
        "project_revision", {"project_id": project_id, "version_id": version_id}, user, request
    )


@router.post("/projects/{project_id}/review-links")
def create_project_review_link(
    project_id: str,
    request: ShareLinkCreate,
    user: User,
):
    link = project_store.create_review_link(project_id, request.version_id, user)
    if link is None:
        raise HTTPException(status_code=404, detail="Project or design version not found.")
    return {
        "id": link["id"],
        "created_at": link["created_at"],
        "url_path": f"/review/{link['token']}",
    }


@router.delete("/projects/{project_id}/review-links/{link_id}")
def revoke_project_review_link(
    project_id: str,
    link_id: str,
    user: User,
):
    revoked = project_store.revoke_review_link(project_id, link_id, user)
    if revoked is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    if not revoked:
        raise HTTPException(status_code=404, detail="Active review link not found.")
    return {"revoked": True}


@router.get("/reviews/{share_token}")
def read_shared_review(share_token: str):
    shared = project_store.get_shared_review(share_token)
    if shared is None:
        raise HTTPException(status_code=404, detail="Review link is invalid or has expired or been revoked.")
    return {
        "project_title": shared["project_title"],
        "category": shared["category"],
        "version_id": shared["version_id"],
        "version_number": shared["version_number"],
        "label": shared["label"],
        "review": shared["review"],
    }


@router.get("/reviews/{share_token}/image")
def read_shared_review_image(share_token: str):
    shared = project_store.get_shared_review(share_token)
    if shared is None:
        raise HTTPException(status_code=404, detail="Review link is invalid or has expired or been revoked.")
    return _version_image(shared["image_path"], shared["mime_type"])


@router.post("/reviews/{share_token}/feedback", status_code=201)
def add_shared_review_feedback(
    share_token: str,
    request: ReviewerFeedbackCreate,
    http_request: Request,
):
    rate_limit("feedback", client_ip(http_request))
    try:
        feedback_id = project_store.add_reviewer_feedback(
            share_token,
            request.model_dump(),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": "3600"}) from exc
    return {"id": feedback_id, "submitted": True}


@router.get("/projects/{project_id}/revision-items")
def read_revision_items(
    project_id: str,
    user: User,
):
    items = project_store.list_revision_items(project_id, user)
    if items is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"items": items}


@router.post("/projects/{project_id}/revision-items/sync")
def sync_revision_items(
    project_id: str,
    user: User,
):
    items = project_store.seed_revision_items(project_id, user)
    if items is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"items": items}


@router.put("/projects/{project_id}/revision-items/{item_id}")
def decide_revision_item(
    project_id: str,
    item_id: str,
    request: RevisionDecision,
    user: User,
):
    item = project_store.decide_revision_item(
        project_id,
        item_id,
        user,
        request.decision,
        request.instruction,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Project or revision item not found.")
    return item
