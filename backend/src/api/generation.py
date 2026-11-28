import csv
from typing import Literal

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

from .. import brand_kits, conversations, project_store
from ..assets import operation_directory, publish
from ..batch_agent import MAX_CSV_BYTES, parse_csv_to_briefs
from ..brand_scraper import extract_urls
from ..brief_parser import parse_brief
from ..clarifier import get_next_question
from ..errors import ApiError
from ..limits import rate_limit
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
from .jobs import submit_operation

router = APIRouter()


@router.post(
    "/chat", response_model=ChatResponse, responses={202: {"description": "Generation job accepted"}}
)
def chat_endpoint(payload: ChatRequest, user: User, request: Request):
    if extract_urls(payload.message):
        rate_limit("scrape", user.id)
    current, questions, revision = conversations.load(user.id, payload.session_id)
    updated = parse_brief(payload.message, current)
    if payload.project_id:
        if not project_store.authorize_project(payload.project_id, user, "edit"):
            raise ApiError(404, "NOT_FOUND", "Project not found.")
        project = project_store.get_project(payload.project_id, user)
        if project:
            if brand := brand_kits.project_context(project, user):
                updated.brand_requirements = brand
            if not updated.use_case:
                updated.use_case = project["brief"].get("intended_use") or None
            if not updated.style:
                updated.style = project["brief"].get("style_direction") or None
    question = get_next_question(updated)
    needs_answer = bool(question and questions < 3)
    reply = question if needs_answer else "Generation ready."
    conversations.save(
        user.id,
        payload.session_id,
        updated,
        questions + int(needs_answer),
        revision,
        payload.message,
        reply or "",
    )
    if needs_answer:
        return ChatResponse(session_id=payload.session_id, reply=question or "", brief=updated)
    output = submit_operation("generate", updated.model_dump(), user, request)
    metadata = {"session_id": payload.session_id, "brief": updated.model_dump(), "is_complete": True}
    if isinstance(output, JSONResponse):
        import json

        return JSONResponse(
            {**metadata, "reply": "Generation queued.", **json.loads(bytes(output.body))},
            status_code=202,
            headers={
                "Location": output.headers["Location"],
                "Retry-After": output.headers["Retry-After"],
            },
        )
    return ChatResponse(
        session_id=payload.session_id,
        brief=updated,
        is_complete=True,
        reply="Generated design variations.",
        **output,
    )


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
        _, suffix = project_store.validate_image(image_bytes)
    except OverflowError as exc:
        raise ApiError(413, "IMAGE_TOO_LARGE", str(exc)) from exc
    except ValueError as exc:
        raise ApiError(422, "INVALID_IMAGE", str(exc)) from exc
    with operation_directory() as directory:
        path = directory / ("upload" + suffix)
        path.write_bytes(image_bytes)
        (asset_id,) = publish(user.id, [path])
    return submit_operation(
        "review", {"asset_id": asset_id, "category": category, "brief": brief}, user, request
    )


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
