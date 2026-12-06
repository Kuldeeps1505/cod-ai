import asyncio
import json
import logging
import os
import uuid
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Dict, Literal

from fastapi import APIRouter, HTTPException, Query, UploadFile, File, Form, Header
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.routing import APIRoute
from PIL import Image, UnidentifiedImageError
from .schemas import (
    ChatRequest, ChatResponse, DesignBrief, PlatformPackRequest,
    TextOverlayRequest, CampaignRequest, RemoveBgRequest,
    RefinementRequest, ABTestRequest, TrendGenRequest, ProjectCreate, ProjectUpdate,
    ReviewerFeedbackCreate, RevisionDecision, RevisionGeneration, ShareLinkCreate,
)
from .brief_parser import parse_brief
from .clarifier import get_next_question
from .prompt_enricher import enrich_prompt
from .design_review import review_design_image
from .flux_client import OUTPUT_DIR
from .providers.base import ImageInput, ProviderError
from .providers.factory import SOURCES, load_settings
from . import project_store

class ProviderRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def provider_errors(request):
            try:
                return await handle(request)
            except ProviderError as exc:
                headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None
                return JSONResponse(
                    status_code=exc.status,
                    content={"detail": str(exc), "code": exc.code},
                    headers=headers,
                )
            except project_store.ProjectDatabaseUnavailable as exc:
                logger.warning("Project database unavailable: %s", exc.__cause__ or exc)
                return JSONResponse(
                    status_code=503,
                    content={"detail": "The project database is unavailable.", "code": "project_database_unavailable"},
                )

        return provider_errors


router = APIRouter(route_class=ProviderRoute)
logger = logging.getLogger(__name__)

MAX_DESIGN_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DESIGN_PIXELS = 60_000_000
DESIGN_IMAGE_FORMATS = {
    "PNG": ("image/png", ".png"),
    "JPEG": ("image/jpeg", ".jpg"),
    "WEBP": ("image/webp", ".webp"),
}

# Chat sessions are local to the FastAPI process.
sessions: Dict[str, dict] = {}


@router.get("/providers/status")
def provider_status():
    settings = load_settings()
    return {
        "demo_mode": settings.demo,
        "providers": settings.routes,
        "image_source": SOURCES[settings.routes["image"]],
        "reference_editing": settings.supports_editing,
        "max_batch_rows": settings.max_batch_rows,
    }


@router.post("/projects")
def create_project(request: ProjectCreate):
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
    image_path, mime_type = asset
    with open(image_path, "rb") as design_file:
        image_bytes = design_file.read(project_store.MAX_UPLOAD_BYTES)
    brief = {key: value for key, value in project["brief"].items() if value}
    brief_text = json.dumps(brief, ensure_ascii=False) if brief else ""
    try:
        review = await asyncio.to_thread(
            review_design_image,
            image_bytes,
            mime_type,
            project["category"],
            brief_text,
        )
    except ProviderError:
        raise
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
    return review


@router.post("/projects/{project_id}/review-links")
async def create_project_review_link(
    project_id: str,
    request: ShareLinkCreate,
    project_token: str = Header(..., alias="X-Project-Token"),
):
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
    revoked = project_store.revoke_review_link(project_id, link_id, project_token)
    if revoked is None:
        raise HTTPException(status_code=404, detail="Project not found or access token is invalid.")
    if not revoked:
        raise HTTPException(status_code=404, detail="Active review link not found.")
    return {"revoked": True}


@router.get("/reviews/{share_token}")
async def read_shared_review(share_token: str):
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
        "generation": shared["generation"],
    }


@router.get("/reviews/{share_token}/image")
async def read_shared_review_image(share_token: str):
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
    return item


@router.post("/projects/{project_id}/versions/{version_id}/regenerate", status_code=201)
def generate_project_revision(
    project_id: str,
    version_id: str,
    request: RevisionGeneration,
    project_token: str = Header(..., alias="X-Project-Token"),
):
    from .flux_client import edit_asset, generate_asset

    project = project_store.get_project(project_id, project_token)
    original = project_store.get_version_asset(project_id, version_id, project_token)
    if project is None or original is None:
        raise HTTPException(status_code=404, detail="Design version not found.")
    revisions = project_store.list_revision_items(project_id, project_token)
    if revisions is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    approved = [
        item["final_instruction"] for item in reversed(revisions)
        if item["decision"] == "accepted" and item["version_id"] == version_id and item["final_instruction"].strip()
    ]
    if not approved:
        raise HTTPException(status_code=422, detail="Accept at least one revision instruction for this version.")
    if sum(len(instruction) for instruction in approved) > 12_000:
        raise HTTPException(status_code=422, detail="Accepted revision instructions must total 12,000 characters or fewer.")

    changes = "\n".join(f"- {instruction}" for instruction in approved)
    prompt = (
        f"Design project: {project['title']} ({project['category']}).\n"
        f"Project brief and existing constraints: {json.dumps(project['brief'], ensure_ascii=False)}\n"
        f"Apply the following owner-approved revisions:\n{changes}"
    )
    if request.mode == "edit":
        prompt += "\nEdit the supplied reference and preserve elements outside the approved changes as closely as possible."
    else:
        prompt = f"Create a new design from the brief and approved revisions.\n{prompt}"

    storage = Path(project_store.upload_directory())
    with TemporaryDirectory(prefix=".revision-", dir=storage) as workdir:
        try:
            if request.mode == "edit":
                path, mime_type = original
                with open(path, "rb") as reference:
                    data = reference.read(project_store.MAX_UPLOAD_BYTES + 1)
                project_store.validate_image(data)
                result = edit_asset(ImageInput(data, mime_type), prompt, output_dir=Path(workdir))
            else:
                result = generate_asset(prompt, output_dir=Path(workdir))

            with result.path.open("rb") as generated:
                image = generated.read(project_store.MAX_UPLOAD_BYTES + 1)
            version = project_store.add_version(
                project_id, project_token, image, result.path.name,
                "Reference image edit" if request.mode == "edit" else "Regenerated design",
                changes, source_version_id=version_id, generation=result.info.as_dict(),
            )
        except (ValueError, OverflowError):
            raise ProviderError("invalid_image", "Project images must be valid PNG, JPEG or WebP files up to 10 MB.") from None
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="The reference image is no longer available.") from None

    if version is None:
        raise HTTPException(status_code=404, detail="Design version not found.")
    return version


@router.post("/design/review")
async def review_uploaded_design(
    file: UploadFile = File(...),
    category: Literal["general", "house_layout", "branding", "graphic_design"] = Form("general"),
    brief: str = Form(""),
):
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
    except ProviderError:
        Path(upload_path).unlink(missing_ok=True)
        raise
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
    from .flux_client import generate_assets_async

    session = sessions.setdefault(request.session_id, {
        "brief": DesignBrief(), "questions_asked": 0, "history": [], "lock": asyncio.Lock(),
    })
    async with session["lock"]:
        updated_brief = await asyncio.to_thread(
            parse_brief, request.message, session["brief"], session["history"],
        )
        session["brief"] = updated_brief
        question = get_next_question(updated_brief)
        if question and session["questions_asked"] < 3:
            session["questions_asked"] += 1
            session["history"] = [
                *session["history"], {"role": "user", "content": request.message},
                {"role": "assistant", "content": question},
            ][-6:]
            return ChatResponse(session_id=request.session_id, reply=question, brief=updated_brief)

        prompt = enrich_prompt(updated_brief)
        assets = await generate_assets_async(
            [f"{prompt} (Variation {i})" for i in range(2)], aspect_ratio=updated_brief.aspect_ratio,
        )
        filenames = [asset.path.name for asset in assets]
        source = assets[0].info.source
        if source == "generated":
            reply = f"I generated {len(assets)} variations based on: {prompt}"
        elif source == "prerecorded":
            reply = f"Showing {len(assets)} prerecorded designs from the classroom library."
        else:
            reply = f"Showing {len(assets)} mock image fixtures."
        session["history"] = [*session["history"], {"role": "user", "content": request.message}][-6:]
        return ChatResponse(
            session_id=request.session_id, reply=reply, is_complete=True, brief=updated_brief,
            generated_image_url=filenames[0], generated_image_urls=filenames,
            generated_assets=[asset.info for asset in assets],
        )


def _studio_image_path(name: str) -> str:
    try:
        path = (OUTPUT_DIR / name).resolve()
        if path.is_relative_to(OUTPUT_DIR.resolve()) and path.is_file():
            return str(path)
    except (OSError, ValueError, RuntimeError):
        pass
    raise HTTPException(status_code=404, detail="Source image not found in studio outputs.")


@router.post("/action/platform-pack")
async def action_platform_pack(request: PlatformPackRequest):
    abs_path = _studio_image_path(request.image_path)
    try:
        from .image_tools import create_platform_pack
        
        paths, zip_path = create_platform_pack(abs_path, request.presets)
        urls = [os.path.basename(p) for p in paths]
        zip_url = os.path.basename(zip_path)
        return {"success": True, "generated_files": urls, "zip_path": zip_url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/action/text-overlay")
async def action_text_overlay(request: TextOverlayRequest):
    abs_path = _studio_image_path(request.image_path)
    try:
        from .image_tools import add_text_overlay
        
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
    abs_path = _studio_image_path(request.image_path)
    try:
        from .image_tools import remove_image_background
        
        new_path = remove_image_background(abs_path)
        return {"success": True, "new_image_path": os.path.basename(new_path)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/drive/status")
async def drive_status():
    """Check if the user has already authorized Google Drive."""
    from .drive_service import is_authorized
    return {"authorized": is_authorized()}

@router.get("/drive/auth-url")
async def drive_auth_url():
    """Return the Google OAuth URL the user should visit to connect Drive."""
    try:
        from .drive_service import get_auth_url
        url = get_auth_url()
        return {"auth_url": url}
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e))

@router.get("/drive/oauth-callback")
async def drive_oauth_callback(code: str = Query(...)):
    """Google redirects here with the auth code. Exchange it for a token."""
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
    image_path = payload.get("image_path")
    if not isinstance(image_path, str) or not image_path:
        raise HTTPException(status_code=422, detail="image_path is required.")
    abs_path = _studio_image_path(image_path)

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
    
    output_dir = OUTPUT_DIR
    abs_path = _studio_image_path(request.image_path)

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
    """
    Iterative Refinement Loop: generates up to N images, using LLM to improve
    the prompt between each round. Returns all iteration images + final best.
    """
    import os
    from .refinement_agent import run_refinement_loop
    
    iters = max(1, min(request.iterations, 4))  # cap at 4 for safety
    result = await asyncio.to_thread(run_refinement_loop, request.prompt, max_iterations=iters)
    
    # Return filenames instead of full paths
    iterations_out = [
        {"round": it["round"], "prompt": it["prompt"], "image": os.path.basename(it["image_path"]), "asset": it["asset"]}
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
    """
    A/B Test Agent: creates two conceptually different prompt variants
    using the configured text and image providers.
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
            "asset": result["variant_a"]["asset"],
        },
        "variant_b": {
            "concept": result["variant_b"]["concept"],
            "prompt": result["variant_b"]["prompt"],
            "image": os.path.basename(result["variant_b"]["image_path"]),
            "asset": result["variant_b"]["asset"],
        },
    }

@router.post("/agent/trend-generate")
async def agent_trend_generate(request: TrendGenRequest):
    """
    Trend-Aware Prompt: injects current trending design keywords into the
    prompt, then uses the configured image provider.
    """
    import os
    from .trend_agent import inject_trends_into_prompt
    from .flux_client import generate_asset

    trend_result = await asyncio.to_thread(
        inject_trends_into_prompt, request.prompt, allow_live=not load_settings().demo,
    )
    asset = await asyncio.to_thread(generate_asset, trend_result["enriched_prompt"])
    
    return {
        "success": True,
        "image": asset.path.name,
        "asset": asset.info.as_dict(),
        "enriched_prompt": trend_result["enriched_prompt"],
        "trends_injected": trend_result["trends_injected"],
    }

@router.post("/agent/batch")
async def agent_batch(file: UploadFile = File(...)):
    """
    Batch Design Agent: accepts a CSV file where each row is a design brief.
    Generates one image per row and returns a ZIP bundle.
    """
    import os
    from .batch_agent import run_batch_agent
    
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="Only CSV files are accepted.")
    
    csv_bytes = await file.read(1024 * 1024 + 1)
    if len(csv_bytes) > 1024 * 1024:
        raise HTTPException(status_code=413, detail="Batch CSV files must be 1 MB or smaller.")
    try:
        csv_content = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="Upload a UTF-8 CSV file.") from None
    try:
        result = await asyncio.to_thread(run_batch_agent, csv_content, str(OUTPUT_DIR))
        return {
            "success": True,
            "total": result["total"],
            "zip_url": result["zip_filename"],
            "results": [
                {"subject": r["subject"], "filename": r["filename"], "asset": r["asset"]}
                for r in result["results"]
            ],
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
