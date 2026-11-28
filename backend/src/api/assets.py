from fastapi import APIRouter, File, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse

from .. import object_storage
from ..assets import lookup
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
    from ..database import database

    with database() as db:
        rows = db.execute(
            """SELECT id, mime_type, size_bytes, created_at FROM design_assets
                          WHERE owner_id = ? ORDER BY created_at DESC, id DESC LIMIT 60""",
            (user.id,),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/assets", status_code=201)
def upload_asset(user: User, file: UploadFile = File(...)):
    from .. import project_store
    from ..assets import operation_directory, publish
    from ..errors import ApiError

    content = file.file.read(project_store.MAX_UPLOAD_BYTES + 1)
    try:
        _, suffix = project_store.validate_image(content)
    except OverflowError as exc:
        raise ApiError(413, "IMAGE_TOO_LARGE", str(exc)) from exc
    except ValueError as exc:
        raise ApiError(422, "INVALID_IMAGE", str(exc)) from exc
    with operation_directory() as directory:
        path = directory / ("upload" + suffix)
        path.write_bytes(content)
        (asset_id,) = publish(user.id, [path])
    return {"asset_id": asset_id}
