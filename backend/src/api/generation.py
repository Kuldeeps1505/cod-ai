import csv
import json
from typing import Literal

from fastapi import APIRouter, File, Form, Request, UploadFile

from .. import brand_kits, conversations, job_store, project_store, workflow_replay
from ..assets import collect_assets, operation_directory, publish
from ..batch_agent import MAX_CSV_BYTES, parse_csv_to_briefs
from ..brand_scraper import extract_urls
from ..brief_parser import parse_brief
from ..clarifier import get_next_question
from ..database import database
from ..errors import ApiError
from ..identity import digest
from ..limits import rate_limit, redis_client
from ..schemas import (
    ABTestRequest,
    AssetRequest,
    CampaignRequest,
    ChatRequest,
    ChatResponse,
    PlatformPackRequest,
    RefinementRequest,
    TextOverlayRequest,
    TrendGenRequest,
)
from .accounts import User
from .jobs import ReviewAsset, accepted, inline_mode, request_key, submit_operation

router = APIRouter()


def _workflow_response(result: dict):
    if "job" in result:
        return accepted(result["job"], **{key: value for key, value in result.items() if key != "job"})
    return result


def _require_queue() -> None:
    if not inline_mode() and redis_client() is None:
        raise ApiError(503, "JOB_QUEUE_UNAVAILABLE", "The job queue is unavailable.", retryable=True)


@router.post(
    "/chat", response_model=ChatResponse, responses={202: {"description": "Generation job accepted"}}
)
def chat_endpoint(payload: ChatRequest, user: User, request: Request):
    if payload.project_id and not project_store.authorize_project(payload.project_id, user, "edit"):
        raise ApiError(404, "NOT_FOUND", "Project not found.")
    key = request_key(request)
    signature = digest(payload.model_dump_json())
    if prior := workflow_replay.replay(user.id, "chat", key, signature):
        return _workflow_response(prior)
    rate_limit("generation", user.id)
    if extract_urls(payload.message):
        rate_limit("scrape", user.id)
    current, questions, revision = conversations.load(user.id, payload.session_id)
    updated = parse_brief(payload.message, current)
    project = project_store.get_project(payload.project_id, user) if payload.project_id else None
    if payload.brand_kit_id:
        updated.brand_requirements = brand_kits.generation_context(
            payload.brand_kit_id, project.get("workspace_id") if project else None, user
        )
    elif project:
        if brand := brand_kits.project_context(project, user):
            updated.brand_requirements = brand
    if project:
        if not updated.use_case:
            updated.use_case = project["brief"].get("intended_use") or None
        if not updated.style:
            updated.style = project["brief"].get("style_direction") or None
    if payload.aspect_ratio:
        updated.aspect_ratio = payload.aspect_ratio
    if payload.target_platform:
        updated.target_platform = payload.target_platform
    question = get_next_question(updated)
    needs_answer = bool(question and questions < 3)
    if not needs_answer:
        _require_queue()
    result = {
        "session_id": payload.session_id,
        "revision": revision + 1,
        "brief": updated.model_dump(),
        "is_complete": not needs_answer,
        "reply": question if needs_answer else "Generation queued.",
    }
    output = None
    job_id = None
    with collect_assets() as assets:
        with database(write=True) as db:
            prior = workflow_replay.claim(db, user.id, "chat", key, signature)
            if prior:
                return _workflow_response(prior)
            if not needs_answer:
                if inline_mode():
                    from ..operations import generate_design

                    output = generate_design(updated, user.id)
                    result.update(output, reply="Generated design variations.")
                    assets.commit(db)
                else:
                    job_input = updated.model_dump()
                    if payload.project_id:
                        job_input["project_id"] = payload.project_id
                    job = job_store.submit(
                        user.id, "generate", job_input, None, request.state.request_id, transaction=db
                    )
                    result["job"] = job
                    job_id = job["id"]
            conversations.save(
                user.id,
                payload.session_id,
                updated,
                questions + int(needs_answer),
                revision,
                payload.message,
                str(result["reply"]),
                transaction=db,
                job_id=job_id,
                output=output,
                project_id=payload.project_id,
            )
            workflow_replay.save(db, user.id, "chat", key, result)
        assets.keep = True
    return _workflow_response(result)


@router.get("/conversations")
def list_conversations(user: User):
    return conversations.recent(user.id)


@router.post("/design/review-asset")
def review_saved_design(payload: ReviewAsset, user: User, request: Request):
    return submit_operation("review", payload.model_dump(), user, request)


@router.get("/conversations/{session_id}")
def get_conversation(session_id: str, user: User):
    brief, _, revision = conversations.load(user.id, session_id)
    return {"brief": brief, "revision": revision, "messages": conversations.history(user.id, session_id)}


@router.post("/design/review")
def review_uploaded_design(
    user: User,
    request: Request,
    file: UploadFile = File(...),
    category: Literal["general", "house_layout", "branding", "graphic_design"] = Form("general"),
    brief: str = Form("", max_length=5000),
):
    image_bytes = file.file.read(project_store.MAX_UPLOAD_BYTES + 1)
    try:
        mime_type, suffix = project_store.validate_image(image_bytes)
    except OverflowError as exc:
        raise ApiError(413, "IMAGE_TOO_LARGE", str(exc)) from exc
    except ValueError as exc:
        raise ApiError(422, "INVALID_IMAGE", str(exc)) from exc
    from hashlib import sha256

    key = request_key(request)
    signature = digest(json.dumps([category, brief, sha256(image_bytes).hexdigest()]))
    if prior := workflow_replay.replay(user.id, "review", key, signature):
        return _workflow_response(prior)
    rate_limit("review", user.id)
    _require_queue()
    with collect_assets() as assets, operation_directory() as directory:
        with database(write=True) as db:
            if prior := workflow_replay.claim(db, user.id, "review", key, signature):
                return _workflow_response(prior)
            path = directory / ("upload" + suffix)
            path.write_bytes(image_bytes)
            (asset_id,) = publish(user.id, [path])
            assets.commit(db)
            if inline_mode():
                from ..operations import review_image

                result = {
                    "design_id": asset_id,
                    "review": review_image(image_bytes, mime_type, category, brief),
                }
            else:
                job = job_store.submit(
                    user.id,
                    "review",
                    {"asset_id": asset_id, "category": category, "brief": brief},
                    None,
                    request.state.request_id,
                    transaction=db,
                )
                result = {"job": job}
            workflow_replay.save(db, user.id, "review", key, result)
        assets.keep = True
    return _workflow_response(result)


@router.post("/action/platform-pack")
def action_platform_pack(payload: PlatformPackRequest, user: User, request: Request):
    return submit_operation("platform_pack", payload.model_dump(), user, request)


@router.post("/action/text-overlay")
def action_text_overlay(payload: TextOverlayRequest, user: User, request: Request):
    return submit_operation("text_overlay", payload.model_dump(), user, request)


@router.post("/action/remove-bg")
def action_remove_bg(payload: AssetRequest, user: User, request: Request):
    return submit_operation("remove_bg", payload.model_dump(), user, request)


@router.post("/action/campaign-pipeline")
def action_campaign_pipeline(payload: CampaignRequest, user: User, request: Request):
    return submit_operation("campaign", payload.model_dump(), user, request)


@router.post("/agent/refine")
def agent_refine(payload: RefinementRequest, user: User, request: Request):
    return submit_operation("refine", payload.model_dump(), user, request)


@router.post("/agent/ab-test")
def agent_ab_test(payload: ABTestRequest, user: User, request: Request):
    return submit_operation("ab_test", payload.model_dump(), user, request)


@router.post("/agent/trend-generate")
def agent_trend_generate(payload: TrendGenRequest, user: User, request: Request):
    return submit_operation("trend", payload.model_dump(), user, request)


@router.post("/agent/batch")
def agent_batch(user: User, request: Request, file: UploadFile = File(...)):
    data = file.file.read(MAX_CSV_BYTES + 1)
    if len(data) > MAX_CSV_BYTES:
        raise ApiError(413, "CSV_TOO_LARGE", "The CSV must be 128 KB or smaller.")
    if not (file.filename or "").lower().endswith(".csv"):
        raise ApiError(422, "INVALID_CSV", "Upload a CSV file.")
    try:
        briefs = parse_csv_to_briefs(data.decode("utf-8-sig"))
    except (ValueError, csv.Error) as exc:
        raise ApiError(422, "INVALID_CSV", "The CSV contains invalid fields, rows, or encoding.") from exc
    return submit_operation("batch", {"briefs": [brief.model_dump() for brief in briefs]}, user, request)
