import asyncio
import json
import logging
import os
import uuid
from io import BytesIO
from typing import Dict, Literal

from fastapi import APIRouter, HTTPException, Query, UploadFile, File, Form, Header
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from PIL import Image, UnidentifiedImageError
from .schemas import (
    ChatRequest, ChatResponse, DesignBrief, PlatformPackRequest,
    TextOverlayRequest, CampaignRequest, RemoveBgRequest,
    RefinementRequest, ABTestRequest, TrendGenRequest, ProjectCreate, ProjectUpdate,
    ReviewerFeedbackCreate, RevisionDecision, ShareLinkCreate, StudyTrialStart,
    StudyDirectPrompt, StudyTrialAccept, StudyTrialSaveVersion,
)
from .brief_parser import parse_brief_with_mode
from .clarifier import get_next_question
from .prompt_enricher import enrich_prompt
from .design_review import review_design_image
from . import project_store
from .study_mode import software_commit, study_mode_enabled

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_DESIGN_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DESIGN_PIXELS = 60_000_000
DESIGN_IMAGE_FORMATS = {
    "PNG": ("image/png", ".png"),
    "JPEG": ("image/jpeg", ".jpg"),
    "WEBP": ("image/webp", ".webp"),
}

# In-memory store for MVP session state
# Structure: { session_id: {"brief": DesignBrief, "questions_asked": int} }
sessions: Dict[str, dict] = {}


def _require_study_mode() -> None:
    if not study_mode_enabled():
        raise HTTPException(status_code=404, detail="Study mode is not enabled.")


def _block_during_study() -> None:
    if study_mode_enabled():
        raise HTTPException(status_code=404, detail="This feature is disabled in study mode.")


@router.post("/study/trials", status_code=201)
async def start_study_trial(request: StudyTrialStart):
    _require_study_mode()
    trial = project_store.start_study_trial(
        participant_pseudonym=request.participant_pseudonym,
        session_id=request.session_id,
        condition=request.condition,
        task_id=request.task_id,
        task_set=request.task_set,
        period=request.period,
        commit=software_commit(),
    )
    return {
        "trial_id": trial["trial_id"],
        "session_id": trial["session_id"],
        "condition": trial["condition"],
        "t_start": trial["t_start"],
    }


@router.post("/study/direct-generate")
async def study_direct_generate(request: StudyDirectPrompt):
    _require_study_mode()
    trial = project_store.get_study_trial(request.trial_id)
    if trial is None or trial["condition"] != "A":
        raise HTTPException(status_code=404, detail="Condition A trial not found.")
    if trial["t_accept"] is not None:
        raise HTTPException(status_code=409, detail="This trial has already been accepted.")

    from .flux_client import FLUX_MODEL_ID, generate_image_repeats_with_status_async

    generated = await generate_image_repeats_with_status_async(request.prompt, count=2)
    output_ids = [uuid.uuid4().hex for _ in generated]
    project_store.record_study_generation(
        request.trial_id,
        "not_applicable",
        request.prompt,
        FLUX_MODEL_ID,
        [
            {
                "output_id": output_id,
                "filename": os.path.basename(item["image_path"]),
                "provider_status": item["provider_status"],
                "mock_flag": item["mock_flag"],
            }
            for output_id, item in zip(output_ids, generated)
        ],
    )
    return {
        "images": [
            {
                "image": os.path.basename(item["image_path"]),
                "study_output_id": output_id,
                "provider_status": item["provider_status"],
                "mock_flag": item["mock_flag"],
            }
            for output_id, item in zip(output_ids, generated)
        ],
    }


@router.post("/study/trials/{trial_id}/accept")
async def accept_study_trial(trial_id: str, request: StudyTrialAccept):
    _require_study_mode()
    existing = project_store.get_study_trial(trial_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Study trial not found.")
    if existing["t_accept"] is not None:
        raise HTTPException(status_code=409, detail="This trial has already been accepted.")
    if existing["condition"] == "B" and (
        existing["review_json"] is None or existing["version_id"] is None
    ):
        raise HTTPException(status_code=409, detail="Review a saved Condition B version before accepting.")
    if (
        existing["condition"] == "B"
        and existing["version_output_id"] != request.output_id
    ):
        raise HTTPException(
            status_code=409,
            detail="Save and review the selected output before accepting it.",
        )
    trial = project_store.accept_study_trial(trial_id, request.output_id)
    if trial is None:
        raise HTTPException(status_code=404, detail="Study trial or generated output not found.")
    return {
        "trial_id": trial_id,
        "t_accept": trial["t_accept"],
        "g_prov": trial["g_prov"],
        "g_real": trial["g_real"],
        "g_log": trial["g_log"],
        "v": trial["v"],
    }


@router.post("/study/trials/{trial_id}/save-version")
async def save_study_trial_version(
    trial_id: str,
    request: StudyTrialSaveVersion,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    _require_study_mode()
    trial = project_store.get_study_trial(trial_id)
    if trial is None or trial["condition"] != "B":
        raise HTTPException(status_code=404, detail="Condition B study trial not found.")
    if trial["t_accept"] is not None:
        raise HTTPException(status_code=409, detail="This trial has already been accepted.")
    if project_store.get_project(request.project_id, project_token) is None:
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    output = project_store.get_study_output(trial_id, request.output_id)
    if output is None:
        raise HTTPException(status_code=404, detail="Generated study output not found.")

    output_directory = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "outputs")
    )
    image_path = os.path.abspath(os.path.join(output_directory, output["filename"]))
    if os.path.dirname(image_path) != output_directory or not os.path.isfile(image_path):
        raise HTTPException(status_code=404, detail="Generated study image is unavailable.")
    with open(image_path, "rb") as image_file:
        image_bytes = image_file.read(project_store.MAX_UPLOAD_BYTES + 1)
    try:
        version = project_store.add_version(
            request.project_id,
            project_token,
            image_bytes,
            output["filename"],
            "Study output",
            f"Study trial {trial_id}",
        )
    except OverflowError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if version is None:
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    if not project_store.attach_study_version(trial_id, version["id"], request.output_id):
        raise HTTPException(status_code=409, detail="Generated output could not be linked to the study trial.")
    return version


@router.post("/projects")
async def create_project(request: ProjectCreate):
    if not request.title.strip():
        raise HTTPException(status_code=422, detail="Project title cannot be blank.")
    return project_store.create_project(
        request.title.strip(),
        request.category,
        request.brief.model_dump(),
    )


@router.get("/projects/{project_id}")
async def read_project(
    project_id: str,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    project = project_store.get_project(project_id, project_token)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    return project


@router.put("/projects/{project_id}")
async def edit_project(
    project_id: str,
    request: ProjectUpdate,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    if not request.title.strip():
        raise HTTPException(status_code=422, detail="Project title cannot be blank.")
    project = project_store.update_project(
        project_id,
        project_token,
        request.title.strip(),
        request.category,
        request.brief.model_dump(),
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    return project


@router.delete("/projects/{project_id}")
async def remove_project(
    project_id: str,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    if not project_store.delete_project(project_id, project_token):
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    return {"deleted": True}


@router.post("/projects/{project_id}/versions")
async def upload_project_version(
    project_id: str,
    file: UploadFile = File(...),
    label: str = Form(""),
    change_notes: str = Form(""),
    project_token: str = Header(..., alias="X-Project-Token"),
):
    if study_mode_enabled():
        raise HTTPException(
            status_code=400,
            detail="Use the study save-version route to associate a generated output.",
        )
    if len(label) > 120 or len(change_notes) > 2000:
        raise HTTPException(status_code=422, detail="Version labels are limited to 120 characters and notes to 2000.")
    image_bytes = await file.read(project_store.MAX_UPLOAD_BYTES + 1)
    try:
        version = project_store.add_version(
            project_id,
            project_token,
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
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    return version


@router.get("/projects/{project_id}/versions/{version_id}/image")
async def get_project_version_image(
    project_id: str,
    version_id: str,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    asset = project_store.get_version_asset(project_id, version_id, project_token)
    if asset is None:
        raise HTTPException(status_code=404, detail="Design version not found.")
    path, mime_type = asset
    return FileResponse(path, media_type=mime_type, headers={"Cache-Control": "private, no-store"})


@router.post("/projects/{project_id}/versions/{version_id}/review")
async def review_project_version(
    project_id: str,
    version_id: str,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    project = project_store.get_project(project_id, project_token)
    asset = project_store.get_version_asset(project_id, version_id, project_token)
    if project is None or asset is None:
        raise HTTPException(status_code=404, detail="Design version not found.")
    if study_mode_enabled():
        trial = project_store.get_study_trial_by_version(version_id)
        if trial is None or trial["condition"] != "B":
            raise HTTPException(status_code=404, detail="Condition B study version not found.")
        if trial["t_accept"] is not None:
            raise HTTPException(status_code=409, detail="This trial has already been accepted.")
    image_path, mime_type = asset
    with open(image_path, "rb") as design_file:
        image_bytes = design_file.read(project_store.MAX_UPLOAD_BYTES)
    brief_text = json.dumps(project["brief"], ensure_ascii=True)
    try:
        review = await asyncio.to_thread(
            review_design_image,
            image_bytes,
            mime_type,
            project["category"],
            brief_text,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        logger.exception("Vision model returned an invalid project review.")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Vision provider request failed during project review.")
        raise HTTPException(status_code=502, detail="The vision provider could not complete the design review.") from exc
    if not project_store.save_version_review(
        project_id, version_id, project_token, review.model_dump()
    ):
        raise HTTPException(status_code=404, detail="Design version not found.")
    if study_mode_enabled() and not project_store.save_study_review_for_version(
        version_id, review.model_dump()
    ):
        raise HTTPException(status_code=500, detail="Study review could not be linked to its trial.")
    return review


@router.post("/projects/{project_id}/review-links")
async def create_project_review_link(
    project_id: str,
    request: ShareLinkCreate,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    _block_during_study()
    link = project_store.create_review_link(project_id, request.version_id, project_token)
    if link is None:
        raise HTTPException(status_code=404, detail="Project or design version not found.")
    return {
        "id": link["id"],
        "created_at": link["created_at"],
        "url_path": f"/review/{link['token']}",
    }


@router.delete("/projects/{project_id}/review-links/{link_id}")
async def revoke_project_review_link(
    project_id: str,
    link_id: str,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    _block_during_study()
    revoked = project_store.revoke_review_link(project_id, link_id, project_token)
    if revoked is None:
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    if not revoked:
        raise HTTPException(status_code=404, detail="Active review link not found.")
    return {"revoked": True}


@router.get("/reviews/{share_token}")
async def read_shared_review(share_token: str):
    _block_during_study()
    shared = project_store.get_shared_review(share_token)
    if shared is None:
        raise HTTPException(status_code=404, detail="Review link is invalid or has been revoked.")
    return {
        "project_title": shared["project_title"],
        "category": shared["category"],
        "version_id": shared["version_id"],
        "version_number": shared["version_number"],
        "label": shared["label"],
        "review": shared["review"],
    }


@router.get("/reviews/{share_token}/image")
async def read_shared_review_image(share_token: str):
    _block_during_study()
    shared = project_store.get_shared_review(share_token)
    if shared is None:
        raise HTTPException(status_code=404, detail="Review link is invalid or has been revoked.")
    return FileResponse(
        shared["image_path"],
        media_type=shared["mime_type"],
        headers={"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"},
    )


@router.post("/reviews/{share_token}/feedback", status_code=201)
async def add_shared_review_feedback(
    share_token: str,
    request: ReviewerFeedbackCreate,
):
    _block_during_study()
    try:
        feedback_id = project_store.add_reviewer_feedback(
            share_token,
            request.model_dump(),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return {"id": feedback_id, "submitted": True}


@router.get("/projects/{project_id}/revision-items")
async def read_revision_items(
    project_id: str,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    items = project_store.list_revision_items(project_id, project_token)
    if items is None:
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    if study_mode_enabled():
        for version_id in {item["version_id"] for item in items}:
            project_store.update_study_revision_count(version_id)
    return {"items": items}


@router.post("/projects/{project_id}/revision-items/sync")
async def sync_revision_items(
    project_id: str,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    items = project_store.seed_revision_items(project_id, project_token)
    if items is None:
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    return {"items": items}


@router.put("/projects/{project_id}/revision-items/{item_id}")
async def decide_revision_item(
    project_id: str,
    item_id: str,
    request: RevisionDecision,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    item = project_store.decide_revision_item(
        project_id,
        item_id,
        project_token,
        request.decision,
        request.instruction,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Project or revision item not found.")
    if study_mode_enabled():
        project_store.update_study_revision_count(item["version_id"])
    return item


@router.post("/design/review")
async def review_uploaded_design(
    file: UploadFile = File(...),
    category: Literal["general", "house_layout", "branding", "graphic_design"] = Form("general"),
    brief: str = Form(""),
):
    _block_during_study()
    if len(brief) > 5000:
        raise HTTPException(status_code=422, detail="The design brief must be 5000 characters or fewer.")

    image_bytes = await file.read(MAX_DESIGN_UPLOAD_BYTES + 1)
    if len(image_bytes) > MAX_DESIGN_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Design images must be 10 MB or smaller.")
    if not image_bytes:
        raise HTTPException(status_code=422, detail="Choose a non-empty image to review.")

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image_format = image.format
            width, height = image.size
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise HTTPException(status_code=422, detail="Upload a valid PNG, JPEG, or WebP design image.") from exc

    if image_format not in DESIGN_IMAGE_FORMATS:
        raise HTTPException(status_code=415, detail="Only PNG, JPEG, and WebP design images are supported.")
    if width * height > MAX_DESIGN_PIXELS:
        raise HTTPException(status_code=413, detail="Design images must have 60 megapixels or fewer.")

    mime_type, extension = DESIGN_IMAGE_FORMATS[image_format]
    upload_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "uploads"))
    os.makedirs(upload_dir, exist_ok=True)
    design_id = uuid.uuid4().hex
    upload_path = os.path.join(upload_dir, f"{design_id}{extension}")
    with open(upload_path, "wb") as uploaded_image:
        uploaded_image.write(image_bytes)

    try:
        review = await asyncio.to_thread(
            review_design_image,
            image_bytes,
            mime_type,
            category,
            brief,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        logger.exception("Vision model returned an invalid design review.")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Vision provider request failed during design review.")
        raise HTTPException(status_code=502, detail="The vision provider could not complete the design review.") from exc

    return {"design_id": design_id, "review": review}


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    session_id = request.session_id
    user_msg = request.message
    study_trial = None
    if study_mode_enabled():
        if not request.trial_id:
            raise HTTPException(status_code=400, detail="Start a Condition B study trial before using chat.")
        study_trial = project_store.get_study_trial(request.trial_id)
        if (
            study_trial is None
            or study_trial["condition"] != "B"
            or study_trial["session_id"] != session_id
        ):
            raise HTTPException(status_code=404, detail="Condition B study trial not found.")
        if study_trial["t_accept"] is not None:
            raise HTTPException(status_code=409, detail="This trial has already been accepted.")
    
    if session_id not in sessions:
        sessions[session_id] = {
            "brief": DesignBrief(),
            "questions_asked": 0
        }
        
    session = sessions[session_id]
    current_brief = session["brief"]
    
    # 1. Parse the user message to update the brief
    updated_brief, parser_mode = parse_brief_with_mode(user_msg, current_brief)
    session["brief"] = updated_brief
    if study_trial is not None:
        project_store.record_study_parse_mode(request.trial_id, parser_mode)
    
    # 2. Check if we need to ask more questions
    next_question = get_next_question(updated_brief)
    
    if next_question and session["questions_asked"] < 3:
        session["questions_asked"] += 1
        return ChatResponse(
            session_id=session_id,
            reply=next_question,
            is_complete=False,
            brief=updated_brief
        )
        
    # 3. If brief is complete or max questions asked, we are ready to generate
    # Enrich prompt for Flux
    flux_prompt = enrich_prompt(updated_brief)
    
    # Trigger image generation
    from .flux_client import generate_image_variations_async
    import os
    
    # Generate 2 variations by default to give user options without hitting rate limits too hard
    study_output_ids = None
    if study_trial is not None:
        from .flux_client import (
            FLUX_MODEL_ID,
            generate_image_repeats_with_status_async,
        )

        generated = await generate_image_repeats_with_status_async(flux_prompt, count=2)
        abs_image_paths = [item["image_path"] for item in generated]
        study_output_ids = [uuid.uuid4().hex for _ in generated]
        project_store.record_study_generation(
            request.trial_id,
            parser_mode,
            flux_prompt,
            FLUX_MODEL_ID,
            [
                {
                    "output_id": output_id,
                    "filename": os.path.basename(item["image_path"]),
                    "provider_status": item["provider_status"],
                    "mock_flag": item["mock_flag"],
                }
                for output_id, item in zip(study_output_ids, generated)
            ],
        )
    else:
        abs_image_paths = await generate_image_variations_async(flux_prompt, count=2)
    
    filenames = [os.path.basename(p) for p in abs_image_paths]
    
    response = ChatResponse(
        session_id=session_id,
        reply=f"Got it! I generated 2 variations based on: {flux_prompt}",
        is_complete=True,
        brief=updated_brief,
        generated_image_url=filenames[0] if filenames else None,  # Keep for backwards compatibility
        generated_image_urls=filenames,
    )
    if study_output_ids is not None:
        return JSONResponse({
            **response.model_dump(),
            "study_output_ids": study_output_ids,
        })
    return response

@router.post("/action/platform-pack")
async def action_platform_pack(request: PlatformPackRequest):
    _block_during_study()
    try:
        from .image_tools import create_platform_pack
        import os
        
        output_dir = os.path.join(os.path.dirname(__file__), "..", "outputs")
        abs_path = os.path.join(output_dir, request.image_path)
        
        paths, zip_path = create_platform_pack(abs_path, request.presets)
        urls = [os.path.basename(p) for p in paths]
        zip_url = os.path.basename(zip_path)
        return {"success": True, "generated_files": urls, "zip_path": zip_url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/action/text-overlay")
async def action_text_overlay(request: TextOverlayRequest):
    _block_during_study()
    try:
        from .image_tools import add_text_overlay
        import os
        
        output_dir = os.path.join(os.path.dirname(__file__), "..", "outputs")
        abs_path = os.path.join(output_dir, request.image_path)
        
        new_path = add_text_overlay(
            abs_path,
            request.heading,
            request.subheading,
            position=request.position,
            font_size=request.font_size,
            text_color=request.text_color,
            add_backplate=request.add_backplate,
            backplate_opacity=request.backplate_opacity,
            text_shadow=request.text_shadow,
        )
        return {"success": True, "new_image_path": os.path.basename(new_path)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/action/remove-bg")
async def action_remove_bg(request: RemoveBgRequest):
    _block_during_study()
    try:
        from .image_tools import remove_image_background
        import os
        
        output_dir = os.path.join(os.path.dirname(__file__), "..", "outputs")
        abs_path = os.path.join(output_dir, request.image_path)
        
        new_path = remove_image_background(abs_path)
        return {"success": True, "new_image_path": os.path.basename(new_path)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/drive/status")
async def drive_status():
    """Check if the user has already authorized Google Drive."""
    _block_during_study()
    from .drive_service import is_authorized
    return {"authorized": is_authorized()}

@router.get("/drive/auth-url")
async def drive_auth_url():
    """Return the Google OAuth URL the user should visit to connect Drive."""
    _block_during_study()
    try:
        from .drive_service import get_auth_url
        url = get_auth_url()
        return {"auth_url": url}
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e))

@router.get("/drive/oauth-callback")
async def drive_oauth_callback(code: str = Query(...)):
    """Google redirects here with the auth code. Exchange it for a token."""
    _block_during_study()
    try:
        from .drive_service import exchange_code_for_token
        exchange_code_for_token(code)
        # Redirect the user back to the frontend after successful auth
        return RedirectResponse(url="http://localhost:3000?drive_connected=true")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"OAuth failed: {str(e)}")

@router.post("/action/drive-upload")
async def action_drive_upload(payload: dict):
    """Upload a local image (by filename) to the user's Google Drive."""
    _block_during_study()
    import os
    image_path = payload.get("image_path", "")
    if not image_path:
        raise HTTPException(status_code=422, detail="image_path is required.")
    
    output_dir = os.path.join(os.path.dirname(__file__), "..", "outputs")
    abs_path = os.path.join(output_dir, image_path)
    
    if not os.path.exists(abs_path):
        raise HTTPException(status_code=404, detail="File not found in outputs directory.")
    
    try:
        from .drive_service import upload_to_google_drive
        result = upload_to_google_drive(abs_path)
        return result
    except PermissionError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/action/campaign-pipeline")
async def action_campaign_pipeline(request: CampaignRequest):
    _block_during_study()
    """
    Agentic Pipeline: Automatically generates a full social media campaign.
    1. Resizes hero image for all 5 platforms.
    2. Applies text variations to specific platforms (e.g., 'Coming Soon' on Story, 'Launch Event' on Post).
    3. Zips all raw and text-overlay variations into a single master campaign bundle.
    """
    import os
    import zipfile
    import uuid
    from .image_tools import create_platform_pack, add_text_overlay, PLATFORM_PRESETS
    
    output_dir = os.path.join(os.path.dirname(__file__), "..", "outputs")
    abs_path = os.path.join(output_dir, request.image_path)
    
    if not os.path.exists(abs_path):
        raise HTTPException(status_code=404, detail="Source image not found.")
        
    session_id = uuid.uuid4().hex[:8]
    campaign_dir = os.path.join(output_dir, f"campaign_{session_id}")
    os.makedirs(campaign_dir, exist_ok=True)
    
    all_campaign_files = []
    
    # 1. Generate base sizes
    presets = list(PLATFORM_PRESETS.keys())
    base_paths, _ = create_platform_pack(abs_path, presets)
    
    # 2. Add text overlays
    for preset_path in base_paths:
        preset_name = os.path.basename(preset_path).replace('.png', '')
        # Copy raw image to campaign dir
        import shutil
        raw_target = os.path.join(campaign_dir, f"{preset_name}_raw.png")
        shutil.copy(preset_path, raw_target)
        all_campaign_files.append(raw_target)
        
        # Add text based on platform (agentic reasoning simulated here)
        if "story" in preset_name:
            # Story gets top position, larger font
            overlay = add_text_overlay(
                preset_path, 
                heading=request.main_heading, 
                subheading=request.sub_heading,
                position="top",
                font_size=120
            )
            text_target = os.path.join(campaign_dir, f"{preset_name}_text.png")
            shutil.copy(overlay, text_target)
            all_campaign_files.append(text_target)
            
        elif "post" in preset_name:
            # Feed posts get bottom position
            overlay = add_text_overlay(
                preset_path, 
                heading=request.main_heading, 
                subheading=request.sub_heading,
                position="bottom",
                font_size=80
            )
            text_target = os.path.join(campaign_dir, f"{preset_name}_text.png")
            shutil.copy(overlay, text_target)
            all_campaign_files.append(text_target)
            
        elif "thumbnail" in preset_name:
            # YouTube thumb gets huge center text
            overlay = add_text_overlay(
                preset_path, 
                heading="NEW RELEASE", 
                subheading=request.main_heading,
                position="center",
                font_size=150
            )
            text_target = os.path.join(campaign_dir, f"{preset_name}_text.png")
            shutil.copy(overlay, text_target)
            all_campaign_files.append(text_target)
            
    # 3. Create master ZIP
    zip_filename = f"full_campaign_{session_id}.zip"
    zip_path = os.path.join(output_dir, zip_filename)
    
    with zipfile.ZipFile(zip_path, 'w') as zf:
        for f in all_campaign_files:
            # Store in zip without the full path
            zf.write(f, os.path.basename(f))
            
    return {
        "success": True, 
        "campaign_zip_url": zip_filename,
        "files_generated": len(all_campaign_files)
    }

# ── NEW AGENTS ─────────────────────────────────────────────────────────────

@router.post("/agent/refine")
async def agent_refine(request: RefinementRequest):
    _block_during_study()
    """
    Iterative Refinement Loop: generates up to N images, using LLM to improve
    the prompt between each round. Returns all iteration images + final best.
    """
    import os
    from .refinement_agent import run_refinement_loop
    
    iters = max(1, min(request.iterations, 4))  # cap at 4 for safety
    result = run_refinement_loop(request.prompt, max_iterations=iters)
    
    # Return filenames instead of full paths
    iterations_out = [
        {"round": it["round"], "prompt": it["prompt"], "image": os.path.basename(it["image_path"])}
        for it in result["iterations"]
    ]
    
    return {
        "success": True,
        "iterations": iterations_out,
        "best_image": os.path.basename(result["best_image_path"]),
        "all_prompts": result["all_prompts"],
    }

@router.post("/agent/ab-test")
async def agent_ab_test(request: ABTestRequest):
    _block_during_study()
    """
    A/B Test Agent: creates two conceptually different prompt variants
    using the LLM and generates both concurrently with FLUX.
    """
    import os
    from .ab_test_agent import run_ab_test
    
    result = await run_ab_test(request.prompt)
    
    return {
        "success": True,
        "variant_a": {
            "concept": result["variant_a"]["concept"],
            "prompt": result["variant_a"]["prompt"],
            "image": os.path.basename(result["variant_a"]["image_path"]),
        },
        "variant_b": {
            "concept": result["variant_b"]["concept"],
            "prompt": result["variant_b"]["prompt"],
            "image": os.path.basename(result["variant_b"]["image_path"]),
        },
    }

@router.post("/agent/trend-generate")
async def agent_trend_generate(request: TrendGenRequest):
    _block_during_study()
    """
    Trend-Aware Prompt: injects current trending design keywords into the
    prompt, then calls FLUX to generate a trend-enriched image.
    """
    import os
    from .trend_agent import inject_trends_into_prompt
    from .flux_client import generate_image_flux
    
    trend_result = inject_trends_into_prompt(request.prompt)
    image_path = generate_image_flux(trend_result["enriched_prompt"])
    
    return {
        "success": True,
        "image": os.path.basename(image_path),
        "enriched_prompt": trend_result["enriched_prompt"],
        "trends_injected": trend_result["trends_injected"],
    }

@router.post("/agent/batch")
async def agent_batch(file: UploadFile = File(...)):
    _block_during_study()
    """
    Batch Design Agent: accepts a CSV file where each row is a design brief.
    Generates one image per row and returns a ZIP bundle.
    """
    import os
    from .batch_agent import run_batch_agent
    
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=422, detail="Only CSV files are accepted.")
    
    csv_content = (await file.read()).decode("utf-8")
    output_dir = os.path.join(os.path.dirname(__file__), "..", "outputs")
    
    try:
        result = run_batch_agent(csv_content, output_dir)
        return {
            "success": True,
            "total": result["total"],
            "zip_url": result["zip_filename"],
            "results": [
                {"subject": r["subject"], "filename": r["filename"]}
                for r in result["results"]
            ],
        }
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
