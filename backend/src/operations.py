import asyncio
import json
import os
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from . import brand_kits, drive_service, job_store, object_storage, project_store
from .ab_test_agent import run_ab_test
from .assets import lookup, on_asset_commit, operation_directory, publish, stage_image
from .batch_agent import run_batch_agent
from .database import database
from .design_review import review_design_image, vision_error
from .errors import ApiError
from .flux_client import generate_image_flux, generate_image_variations_async, uses_mock_images
from .identity import Principal, now
from .image_tools import PLATFORM_PRESETS, add_text_overlay, create_platform_pack, remove_image_background
from .prompt_enricher import apply_exact_text, enrich_prompt, image_dimensions
from .refinement_agent import run_refinement_loop
from .schemas import (
    ABTestRequest,
    AssetRequest,
    CampaignRequest,
    DesignBrief,
    PlatformPackRequest,
    RefinementRequest,
    TextOverlayRequest,
    TrendGenRequest,
)
from .trend_agent import inject_trends_into_prompt


def action_platform_pack(request: PlatformPackRequest, user_id: str):
    with operation_directory():
        paths, archive = create_platform_pack(
            stage_image(user_id, request.asset_id), list(dict.fromkeys(request.presets))
        )
        *files, archive_id = publish(user_id, [*paths, archive])
    return {"success": True, "generated_files": files, "zip_path": archive_id}


def action_text_overlay(request: TextOverlayRequest, user_id: str):
    with operation_directory():
        source = stage_image(user_id, request.asset_id)
        path = add_text_overlay(source, **request.model_dump(exclude={"asset_id"}))
        (asset_id,) = publish(user_id, [path])
    return {"success": True, "new_image_path": asset_id}


def action_remove_bg(request: AssetRequest, user_id: str):
    with operation_directory():
        path = remove_image_background(stage_image(user_id, request.asset_id))
        (asset_id,) = publish(user_id, [path])
    return {"success": True, "new_image_path": asset_id}


def action_campaign_pipeline(request: CampaignRequest, user_id: str):
    with operation_directory() as directory:
        source = stage_image(user_id, request.asset_id)
        raw_paths, _ = create_platform_pack(source, list(PLATFORM_PRESETS))
        archive = directory / "campaign.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            for path in raw_paths:
                preset = os.path.basename(path).removesuffix(".png")
                bundle.write(path, f"{preset}_raw.png")
                position: Literal["top", "bottom", "center"] = "bottom"
                heading, subheading, size = request.main_heading, request.sub_heading, 80
                if "story" in preset:
                    position, size = "top", 120
                elif "thumbnail" in preset:
                    heading, subheading, position, size = "NEW RELEASE", request.main_heading, "center", 150
                overlay = add_text_overlay(path, heading, subheading, position=position, font_size=size)
                bundle.write(overlay, f"{preset}_text.png")
        (asset_id,) = publish(user_id, [archive])
    return {"success": True, "campaign_zip_url": asset_id, "files_generated": len(raw_paths) * 2}


def agent_refine(request: RefinementRequest, user_id: str, report):
    with operation_directory():
        result = run_refinement_loop(request.prompt, max_iterations=request.iterations, report=report)
        iterations = result["iterations"]
        identifiers = dict(
            zip(
                [item["image_path"] for item in iterations],
                publish(user_id, [item["image_path"] for item in iterations]),
                strict=True,
            )
        )
    return {
        "success": True,
        "iterations": [
            {**{k: v for k, v in item.items() if k != "image_path"}, "image": identifiers[item["image_path"]]}
            for item in iterations
        ],
        "best_image": identifiers[result["best_image_path"]],
        "all_prompts": result["all_prompts"],
    }


def agent_ab_test(request: ABTestRequest, user_id: str):
    with operation_directory():
        result = asyncio.run(run_ab_test(request.prompt))
        identifiers = publish(user_id, [variant["image_path"] for variant in result.values()])
    variants = {
        key: {"concept": variant["concept"], "prompt": variant["prompt"], "image": asset_id}
        for (key, variant), asset_id in zip(result.items(), identifiers, strict=True)
    }
    group = uuid.uuid4().hex

    def persist(db):
        db.execute(
            "INSERT INTO variant_groups VALUES (?, ?, ?, ?, ?, ?)",
            (group, user_id, *identifiers, json.dumps(variants), now()),
        )

    on_asset_commit(persist)
    return {"success": True, "group_id": group, **variants}


def agent_trend_generate(request: TrendGenRequest, user_id: str):
    with operation_directory():
        trend = inject_trends_into_prompt(request.prompt)
        (asset_id,) = publish(user_id, [generate_image_flux(trend["enriched_prompt"])])
    return {"success": True, "image": asset_id, **trend}


def generate_design(brief: DesignBrief, user_id: str) -> dict:
    prompt = enrich_prompt(brief)
    width, height = image_dimensions(brief)
    with operation_directory():
        paths = asyncio.run(generate_image_variations_async(prompt, count=2, width=width, height=height))
        result = publish(user_id, [apply_exact_text(path, brief) for path in paths])
    return {
        "generated_image_url": result[0],
        "generated_image_urls": result,
        "mock": uses_mock_images(),
        "generation_prompt": prompt,
    }


def review_asset(user_id: str, asset_id: str, category: str, brief: str) -> dict:
    asset = lookup(user_id, asset_id)
    with asset.open() as body:
        image = body.read(project_store.MAX_UPLOAD_BYTES + 1)
    if not asset.mime_type.startswith("image/") or len(image) > project_store.MAX_UPLOAD_BYTES:
        raise ApiError(422, "INVALID_IMAGE", "Choose a supported image up to 10 MB.")
    return {"design_id": asset_id, "review": review_image(image, asset.mime_type, category, brief)}


def review_image(image: bytes, mime_type: str, category: str, brief: str) -> dict:
    try:
        return review_design_image(image, mime_type, category, brief).model_dump()
    except Exception as exc:
        raise vision_error(exc) from exc


def drive_upload(user_id: str, asset_id: str) -> dict:
    asset = lookup(user_id, asset_id)
    if not asset.mime_type.startswith("image/") or asset.size > 20 * 1024 * 1024:
        raise ApiError(422, "INVALID_ASSET_TYPE", "Choose an image up to 20 MB.")
    with operation_directory() as directory, asset.open() as body:
        path = directory / asset.filename
        path.write_bytes(body.read(20 * 1024 * 1024 + 1))
        return drive_service.upload_to_google_drive(user_id, path, asset.mime_type)


def execute_operation(job: dict, payload: dict) -> dict:
    kind = job["kind"]
    owner = job["owner_id"]
    progress = (
        (lambda value: job_store.progress(job, value)) if job.get("lease_token") else (lambda value: None)
    )
    operations: dict[str, tuple[type[BaseModel], Callable]] = {
        "generate": (DesignBrief, generate_design),
        "ab_test": (ABTestRequest, agent_ab_test),
        "trend": (TrendGenRequest, agent_trend_generate),
        "platform_pack": (PlatformPackRequest, action_platform_pack),
        "text_overlay": (TextOverlayRequest, action_text_overlay),
        "remove_bg": (AssetRequest, action_remove_bg),
        "campaign": (CampaignRequest, action_campaign_pipeline),
    }
    if kind in operations:
        model, action = operations[kind]
        return action(model.model_validate(payload), owner)
    if kind == "refine":
        return agent_refine(RefinementRequest.model_validate(payload), owner, progress)
    if kind == "batch":
        with operation_directory() as directory:
            result = run_batch_agent(
                [DesignBrief.model_validate(brief) for brief in payload["briefs"]], directory, progress
            )
            (identifier,) = publish(owner, [result.pop("zip_path")])
        return {"success": True, "zip_url": identifier, **result}
    if kind == "review":
        return review_asset(owner, payload["asset_id"], payload["category"], payload["brief"])
    if kind == "drive_upload":
        return drive_upload(owner, payload["asset_id"])

    with database() as db:
        row = db.execute(
            "SELECT id, email, display_name, app_role FROM users WHERE id = ?", (owner,)
        ).fetchone()
    if not row:
        raise ApiError(404, "ACCOUNT_NOT_FOUND", "Account not found.")
    actor = Principal(**dict(row), session_hash="")
    project_id, version_id = payload["project_id"], payload["version_id"]
    permission = "review" if kind == "project_review" else "edit"
    if not project_store.authorize_project(project_id, actor, permission):
        raise ApiError(404, "NOT_FOUND", "Design version not found.")
    project = project_store.get_project(project_id, actor)
    asset = project_store.get_version_asset(project_id, version_id, actor)
    if project is None or asset is None:
        raise ApiError(404, "NOT_FOUND", "Design version not found.")
    if kind == "project_review":
        path, mime_type = asset
        try:
            with object_storage.open_version(Path(path)) as source:
                review = review_design_image(
                    source.read(project_store.MAX_UPLOAD_BYTES + 1),
                    mime_type,
                    project["category"],
                    json.dumps(project["brief"]),
                )
        except Exception as exc:
            raise vision_error(exc) from exc

        def store_review(db):
            if not project_store.save_version_review(project_id, version_id, actor, review.model_dump(), db):
                raise ApiError(404, "NOT_FOUND", "Design version not found.")

        on_asset_commit(store_review)
        return review.model_dump()
    if kind == "project_revision":
        revisions = project_store.list_revision_items(project_id, actor) or []
        accepted = [
            item["final_instruction"]
            for item in revisions
            if item["version_id"] == version_id and item["decision"] == "accepted"
        ]
        if not accepted:
            raise ApiError(
                409, "NO_APPROVED_CHANGES", "Approve revision instructions for this version first."
            )
        changes = "\n".join(accepted)[:2000]
        brief = DesignBrief(
            subject=project["title"],
            use_case=project["brief"].get("intended_use", "")[:500],
            style=project["brief"].get("style_direction", "")[:500],
            brand_requirements=brand_kits.project_context(project, actor),
        )
        # Give the visual reviewer the source. The generation provider currently supports text-to-image.
        path, mime_type = asset
        try:
            with object_storage.open_version(Path(path)) as source:
                original = review_design_image(
                    source.read(project_store.MAX_UPLOAD_BYTES + 1),
                    mime_type,
                    project["category"],
                    "Describe the existing design elements to preserve.",
                )
        except Exception as exc:
            raise vision_error(exc) from exc
        prompt = (
            f"{enrich_prompt(brief)}\nProject brief: {json.dumps(project['brief'])[:1500]}"
            f"\nExisting design: {original.current_state[:1200]}\n"
            f"Approved changes: {changes}. Preserve other visual elements where possible."
        )
        with operation_directory():
            (image_id,) = publish(owner, [generate_image_flux(prompt)])
        return {"asset_id": image_id, "source_version_id": version_id}
    raise ApiError(422, "INVALID_JOB_KIND", "Unsupported job kind.")
