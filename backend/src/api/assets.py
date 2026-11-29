from pathlib import PurePath
from typing import Literal

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse
from pydantic import BaseModel

from .. import object_storage
from ..assets import collect_assets, lookup
from ..database import database
from ..errors import ApiError
from ..identity import now
from ..schemas import AssetId
from .accounts import User

router = APIRouter()


@router.get("/assets/{asset_id}")
def download_asset(asset_id: AssetId, user: User, download: bool = False):
    asset = lookup(user.id, asset_id)
    filename = asset.filename if download else None
    headers = {"Cache-Control": "private, no-store"}
    if url := object_storage.signed_download(asset.object_key, asset.mime_type, filename):
        return RedirectResponse(url, headers=headers)
    handle = asset.open()

    def content():
        with handle:
            yield from iter(lambda: handle.read(64 * 1024), b"")

    headers["Content-Length"] = str(asset.size)
    if filename:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return StreamingResponse(content(), media_type=asset.mime_type, headers=headers)


@router.get("/assets")
def list_assets(user: User):
    with database() as db:
        rows = db.execute(
            """SELECT id, mime_type, size_bytes, created_at FROM design_assets
                          WHERE owner_id = ? AND archived_at IS NULL ORDER BY created_at DESC, id DESC LIMIT 60""",
            (user.id,),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/assets", status_code=201)
def upload_asset(user: User, file: UploadFile = File(...)):
    from .. import project_store
    from ..assets import operation_directory, publish

    content = file.file.read(project_store.MAX_UPLOAD_BYTES + 1)
    try:
        _, suffix = project_store.validate_image(content)
    except OverflowError as exc:
        raise ApiError(413, "IMAGE_TOO_LARGE", str(exc)) from exc
    except ValueError as exc:
        raise ApiError(422, "INVALID_IMAGE", str(exc)) from exc
    with collect_assets() as assets, operation_directory() as directory:
        path = directory / ("upload" + suffix)
        path.write_bytes(content)
        (asset_id,) = publish(user.id, [path])
        with database(write=True) as db:
            assets.commit(db)
            title = PurePath((file.filename or "").replace(chr(92), "/")).name[:150]
            db.execute("UPDATE design_assets SET title = ? WHERE id = ?", (title or None, asset_id))
        assets.keep = True
    return {"asset_id": asset_id}


@router.get("/asset-library")
def asset_library(
    user: User,
    search: str = Query("", max_length=120),
    kind: Literal["all", "image", "export"] = "all",
    sort: Literal["recent", "oldest"] = "recent",
    after: AssetId | None = None,
    limit: int = Query(24, ge=1, le=60),
    archived: bool = False,
):
    with database() as db:
        timestamp = None
        if after:
            cursor = db.execute(
                "SELECT created_at FROM design_assets WHERE owner_id = ? AND id = ?", (user.id, after)
            ).fetchone()
            if not cursor:
                raise ApiError(404, "ASSET_NOT_FOUND", "This page is no longer available.")
            timestamp = cursor["created_at"]
        rows = db.execute(
            """SELECT a.id, a.mime_type, a.size_bytes, a.width, a.height, a.created_at, a.archived_at,
              COALESCE(a.title, CASE WHEN j.kind = 'generate' THEN 'Generated design'
              WHEN a.mime_type = 'application/zip' THEN 'Design export' ELSE 'Design image' END) AS title
            FROM design_assets a LEFT JOIN generation_jobs j ON j.id = a.job_id
            WHERE a.owner_id = ? AND (a.archived_at IS NOT NULL) = ?
              AND (? = 'all' OR (? = 'image' AND a.mime_type LIKE ?) OR
                   (? = 'export' AND a.mime_type = 'application/zip'))
              AND (? = '' OR LOWER(COALESCE(a.title, 'design') || ' ' || a.id || ' ' ||
                   COALESCE(j.kind, '') || ' ' || a.mime_type) LIKE ?)
              AND (CAST(? AS TEXT) IS NULL OR
                  (? = 'recent' AND (a.created_at < ? OR (a.created_at = ? AND a.id < ?))) OR
                  (? = 'oldest' AND (a.created_at > ? OR (a.created_at = ? AND a.id > ?))))
            ORDER BY
                CASE WHEN ? = 'recent' THEN a.created_at END DESC, CASE WHEN ? = 'recent' THEN a.id END DESC,
                a.created_at ASC, a.id ASC LIMIT ?""",
            (
                user.id,
                archived,
                kind,
                kind,
                "image/%",
                kind,
                search,
                f"%{search.casefold().strip()}%",
                timestamp,
                sort,
                timestamp,
                timestamp,
                after,
                sort,
                timestamp,
                timestamp,
                after,
                sort,
                sort,
                limit + 1,
            ),
        ).fetchall()
    return {
        "items": [dict(row) for row in rows[:limit]],
        "next_cursor": rows[limit - 1]["id"] if len(rows) > limit else None,
    }


class AssetArchive(BaseModel):
    archived: bool


@router.patch("/asset-library/{asset_id}", status_code=204)
def archive_asset(asset_id: AssetId, payload: AssetArchive, user: User):
    with database(write=True) as db:
        result = db.execute(
            "UPDATE design_assets SET archived_at = ? WHERE id = ? AND owner_id = ?",
            (now() if payload.archived else None, asset_id, user.id),
        )
        if result.rowcount != 1:
            raise ApiError(404, "ASSET_NOT_FOUND", "Asset not found.")
