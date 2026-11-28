import asyncio
import json
import os
import time
from typing import Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from .. import job_store, project_store
from ..assets import lookup
from ..errors import ApiError
from ..limits import rate_limit, redis_client
from ..schemas import (
    ABTestRequest,
    AssetId,
    AssetRequest,
    CampaignRequest,
    DesignBrief,
    PlatformPackRequest,
    RefinementRequest,
    TextOverlayRequest,
    TrendGenRequest,
)
from .accounts import User

router = APIRouter()


class ReviewAsset(AssetRequest):
    category: Literal["general", "house_layout", "branding", "graphic_design"] = "general"
    brief: str = Field(default="", max_length=5000)


class ProjectVersion(BaseModel):
    project_id: AssetId
    version_id: AssetId


class Batch(BaseModel):
    briefs: list[DesignBrief] = Field(min_length=1, max_length=12)


OPERATIONS: dict[str, tuple[type[BaseModel], str]] = {
    "generate": (DesignBrief, "generation"),
    "refine": (RefinementRequest, "generation"),
    "ab_test": (ABTestRequest, "generation"),
    "trend": (TrendGenRequest, "generation"),
    "batch": (Batch, "batch"),
    "review": (ReviewAsset, "review"),
    "project_review": (ProjectVersion, "review"),
    "project_revision": (ProjectVersion, "generation"),
    "platform_pack": (PlatformPackRequest, "generation"),
    "text_overlay": (TextOverlayRequest, "generation"),
    "remove_bg": (AssetRequest, "generation"),
    "campaign": (CampaignRequest, "generation"),
    "drive_upload": (AssetRequest, "generation"),
}


class JobCreate(BaseModel):
    kind: str = Field(min_length=1, max_length=32)
    payload: dict


def inline_mode() -> bool:
    from ..config import settings

    return os.getenv("JOB_EXECUTION") == "inline" and not settings().secure


def submit_operation(kind: str, payload: dict, user: User, request: Request, *, force_queue: bool = False):
    model, rate = OPERATIONS[kind]
    try:
        normalized = model.model_validate(payload).model_dump()
    except ValidationError as exc:
        raise ApiError(422, "INVALID_JOB_INPUT", "Check the job input and try again.") from exc
    rate_limit(rate, user.id)
    if asset_id := normalized.get("asset_id"):
        asset = lookup(user.id, asset_id)
        if not asset.mime_type.startswith("image/"):
            raise ApiError(415, "INVALID_ASSET_TYPE", "Choose an image asset.")
    if kind in {"project_review", "project_revision"}:
        permission = "review" if kind == "project_review" else "edit"
        if not project_store.authorize_project(normalized["project_id"], user, permission):
            raise ApiError(404, "NOT_FOUND", "Design version not found.")
    if not force_queue and inline_mode():
        from ..operations import execute_operation

        return execute_operation({"kind": kind, "owner_id": user.id}, normalized)
    if redis_client() is None and not inline_mode():
        raise ApiError(503, "JOB_QUEUE_UNAVAILABLE", "The job queue is unavailable.", retryable=True)
    key = request_key(request)
    job = job_store.submit(user.id, kind, normalized, key, request.state.request_id)
    return accepted(job)


def request_key(request: Request) -> str | None:
    key = request.headers.get("Idempotency-Key")
    if key and (not key.isascii() or not key.isprintable() or len(key) > 128):
        raise ApiError(
            422, "INVALID_IDEMPOTENCY_KEY", "The idempotency key must be up to 128 ASCII characters."
        )
    return key or None


def accepted(job: dict, **metadata):
    dispatch_task = None
    if job["state"] == "PENDING" and not inline_mode() and redis_client() is not None:
        from ..worker import dispatch

        dispatch_task = BackgroundTask(dispatch, job["id"])
    return JSONResponse(
        {"job": job, **metadata},
        status_code=202,
        background=dispatch_task,
        headers={"Location": f"/api/v1/jobs/{job['id']}", "Retry-After": "2"},
    )


@router.post("/jobs", status_code=202)
def create_job(payload: JobCreate, user: User, request: Request):
    if payload.kind not in OPERATIONS:
        raise ApiError(422, "INVALID_JOB_KIND", "Unsupported job kind.")
    return submit_operation(payload.kind, payload.payload, user, request, force_queue=True)


@router.get("/jobs")
def list_jobs(
    user: User,
    after: str = Query("", max_length=64),
    limit: int = Query(50, ge=1, le=100),
    state: Literal[
        "", "PENDING", "QUEUED", "PROCESSING", "RETRYING", "COMPLETED", "FAILED", "CANCELLED"
    ] = "",
):
    items, next_cursor = job_store.list_jobs(user.id, after, limit, state)
    return {"items": items, "next_cursor": next_cursor}


@router.get("/jobs/{identifier}")
def read_job(identifier: AssetId, user: User):
    return job_store.read(user.id, identifier)


@router.get("/jobs/{identifier}/result")
def read_result(identifier: AssetId, user: User):
    return job_store.result(user.id, identifier)


@router.post("/jobs/{identifier}/cancel")
def cancel_job(identifier: AssetId, user: User):
    return job_store.cancel(user.id, identifier)


@router.post("/jobs/{identifier}/retry", status_code=202)
def retry_job(identifier: AssetId, user: User):
    rate_limit("generation", user.id)
    return accepted(job_store.requeue(user.id, identifier))


@router.get("/jobs/{identifier}/events")
async def job_events(identifier: AssetId, user: User, request: Request):
    from ..identity import require_user

    initial = await run_in_threadpool(job_store.read, user.id, identifier)

    async def events():
        job = initial
        previous = ""
        keepalive = time.monotonic()
        stop = time.monotonic() + 45
        while not await request.is_disconnected():
            payload = json.dumps(job)
            if payload != previous:
                yield f"event: job\ndata: {payload}\n\n"
                previous = payload
            if job["state"] in job_store.TERMINAL or time.monotonic() >= stop:
                return
            if time.monotonic() - keepalive >= 10:
                yield ": keepalive\n\n"
                keepalive = time.monotonic()
            await asyncio.sleep(2)
            try:
                await run_in_threadpool(require_user, request)
                job = await run_in_threadpool(job_store.read, user.id, identifier)
            except ApiError:
                return

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store", "X-Accel-Buffering": "no"},
    )
