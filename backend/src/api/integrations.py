from fastapi import APIRouter, Query, Request
from fastapi.responses import RedirectResponse

from .. import drive_service
from ..config import settings
from ..schemas import AssetRequest
from .accounts import User
from .jobs import submit_operation

router = APIRouter()


@router.get("/drive/status")
def drive_status(user: User):
    return {"authorized": drive_service.is_authorized(user.id)}


@router.post("/drive/auth-url")
def drive_auth_url(user: User):
    return {"auth_url": drive_service.get_auth_url(user)}


@router.get("/drive/oauth-callback")
def drive_oauth_callback(
    user: User,
    code: str = Query(..., min_length=1, max_length=2048),
    state: str = Query(..., min_length=32, max_length=128),
):
    drive_service.finish_authorization(user, state, code)
    return RedirectResponse(settings().frontend_origin + "/?drive_connected=true")


@router.delete("/drive", status_code=204)
def drive_disconnect(user: User):
    drive_service.disconnect(user)


@router.post("/action/drive-upload")
def action_drive_upload(payload: AssetRequest, user: User, request: Request):
    return submit_operation("drive_upload", payload.model_dump(), user, request)
