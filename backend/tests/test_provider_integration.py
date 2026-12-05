import asyncio
import base64
import json
import multiprocessing
import os
import sys
import threading
import time
from email import policy
from email.parser import BytesParser
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import api_routes, flux_client, project_store
from src.brief_parser import parse_brief
from src.design_review import review_design_image
from src.providers import cloudflare_provider as cloudflare
from src.providers import gemini_api_provider as gemini
from src.providers.base import ProviderError
from src.providers.factory import get_provider, load_settings
from src.providers.gemini_api_provider import GeminiApiProvider, inference_slot
from src.schemas import DesignBrief


def png(color="blue", size=(13, 8)):
    buffer = BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def content(*parts, finish_reason="STOP"):
    return httpx.Response(200, json={
        "candidates": [{"finishReason": finish_reason, "content": {"parts": list(parts)}}],
    })


def image_part(color="blue"):
    return {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png(color)).decode()}}


@pytest.fixture
def gemini_transport(monkeypatch, tmp_path):
    monkeypatch.setattr(gemini, "SLOT_DIRECTORY", tmp_path / "coordination")
    real_client = httpx.Client

    def attach(callback):
        monkeypatch.setattr(gemini.httpx, "Client", lambda **kwargs: real_client(
            transport=httpx.MockTransport(callback), **kwargs,
        ))

    return attach


def gemini_provider(key="test-key"):
    return GeminiApiProvider(key, {
        "text": "test-text", "vision": "test-vision", "image": "test-image", "edit": "test-image",
    }, 2)


def app_client():
    app = FastAPI()
    app.include_router(api_routes.router, prefix="/api")
    return TestClient(app)


@pytest.fixture
def cloudflare_transport(monkeypatch):
    monkeypatch.setenv("AI_DEMO_MODE", "true")
    monkeypatch.setenv("AI_TEXT_PROVIDER", "mock")
    monkeypatch.setenv("AI_IMAGE_PROVIDER", "cloudflare")
    monkeypatch.setenv("AI_IMAGE_MODE", "provider")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "test-token")
    real_client = httpx.Client

    def attach(callback):
        monkeypatch.setattr(cloudflare.httpx, "Client", lambda **kwargs: real_client(
            transport=httpx.MockTransport(callback), **kwargs,
        ))

    return attach


def multipart_fields(request):
    content_type = request.headers["content-type"]
    assert content_type.startswith("multipart/form-data; boundary=")
    message = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {content_type}\r\n\r\n".encode() + request.content,
    )
    return {part.get_param("name", header="content-disposition"): part for part in message.iter_parts()}


def cloudflare_image(data):
    return httpx.Response(200, json={"success": True, "result": {"image": base64.b64encode(data).decode()}})


def test_cloudflare_generates_studio_chat_variations(cloudflare_transport, monkeypatch, tmp_path):
    generate_asset = flux_client.generate_asset
    monkeypatch.setattr(flux_client, "generate_asset", lambda prompt, **kwargs: generate_asset(
        prompt, output_dir=tmp_path, **kwargs,
    ))
    prompts = []

    def respond(request):
        assert request.method == "POST"
        assert request.url == f"https://api.cloudflare.com/client/v4/accounts/{'a' * 32}/ai/run/{cloudflare.IMAGE_MODEL}"
        assert request.headers["Authorization"] == "Bearer test-token"
        parts = multipart_fields(request)
        assert set(parts) == {"prompt", "width", "height"}
        assert parts["width"].get_content() == parts["height"].get_content() == "1024"
        prompts.append(parts["prompt"].get_content())
        return cloudflare_image(png(size=(16, 16)))

    cloudflare_transport(respond)
    response = app_client().post("/api/chat", json={
        "session_id": "cloudflare-chat", "message": "A vibrant minimalist square poster for the art show",
    })
    assert response.status_code == 200
    assert len(prompts) == 2 and prompts[0] != prompts[1]
    result = response.json()
    for filename, asset in zip(result["generated_image_urls"], result["generated_assets"], strict=True):
        assert asset["source"] == "generated" and asset["provider"] == "cloudflare"
        assert asset["model"] == cloudflare.IMAGE_MODEL
        assert asset["parameters"] == {"requested_width": "1024", "requested_height": "1024"}
        assert (tmp_path / filename).is_file()


def test_cloudflare_reference_edit_saves_new_private_version(cloudflare_transport, monkeypatch, tmp_path):
    monkeypatch.setenv("CODAI_PROJECT_DB", str(tmp_path / "projects.db"))
    monkeypatch.setenv("CODAI_UPLOAD_DIR", str(tmp_path / "uploads"))
    project = project_store.create_project("Classroom artwork", "branding", {})
    project_id, token = project["id"], project["access_token"]
    source = png("white", size=(1200, 800))
    first = project_store.add_version(project_id, token, source, "source.png", "Initial", "")
    item = project_store.add_revision_item(project_id, token, first["id"], "owner", "change", "Use cobalt accents", "")
    project_store.decide_revision_item(project_id, item["id"], token, "accepted", "Use cobalt accents")

    def respond(request):
        parts = multipart_fields(request)
        assert "Use cobalt accents" in parts["prompt"].get_content()
        assert parts["input_image_0"].get_content_type() == "image/png"
        with Image.open(BytesIO(parts["input_image_0"].get_payload(decode=True))) as reference:
            assert reference.size == (511, 341)
            assert reference.getpixel((0, 0)) == (255, 255, 255, 255)
        return cloudflare_image(png("blue", size=(24, 16)))

    transport = Mock(side_effect=respond)
    cloudflare_transport(transport)
    client = app_client()
    url = f"/api/projects/{project_id}/versions/{first['id']}"
    denied = client.post(f"{url}/regenerate", headers={"X-Project-Token": "wrong"}, json={"mode": "edit"})
    assert denied.status_code == 404
    transport.assert_not_called()
    headers = {"X-Project-Token": token}
    saved = client.post(f"{url}/regenerate", headers=headers, json={"mode": "edit"})
    assert saved.status_code == 201, saved.text
    version = saved.json()
    assert version["source_version_id"] == first["id"]
    assert version["generation"]["provider"] == "cloudflare"
    assert client.get(f"{url}/image", headers=headers).content == source
    edited = client.get(f"/api/projects/{project_id}/versions/{version['id']}/image", headers=headers)
    assert edited.headers["Cache-Control"] == "private, no-store" and edited.content != source
    transport.assert_called_once()


def test_cloudflare_catalog_check_uses_no_generation(cloudflare_transport):
    def respond(request):
        assert request.method == "GET" and request.url.path.endswith("/ai/models/search")
        assert request.url.params["search"] == "flux-2-klein-4b"
        return httpx.Response(200, json={"success": True, "result": [{"name": cloudflare.IMAGE_MODEL}]})

    cloudflare_transport(respond)
    assert get_provider("image").check_health()["models"] == [{"name": cloudflare.IMAGE_MODEL}]


def test_cloudflare_quota_response_is_forwarded(cloudflare_transport):
    transport = Mock(return_value=httpx.Response(429, headers={"Retry-After": "17"}))
    cloudflare_transport(transport)
    response = app_client().post("/api/agent/trend-generate", json={"prompt": "A club poster"})
    assert response.status_code == 429 and response.headers["Retry-After"] == "17"
    assert response.json()["code"] == "rate_limit"
    transport.assert_called_once()


@pytest.mark.parametrize(("result", "error_code"), [({}, "missing_image"), ({"image": "@@@"}, "image_download")])
def test_cloudflare_rejects_unusable_image_responses(cloudflare_transport, tmp_path, result, error_code):
    cloudflare_transport(lambda request: httpx.Response(200, json={"success": True, "result": result}))
    with pytest.raises(ProviderError) as error:
        flux_client.generate_asset("Draw a poster", output_dir=tmp_path)
    assert error.value.code == error_code
    assert list(tmp_path.iterdir()) == []


def test_model_discovery_uses_pagination_and_backend_key(gemini_transport):
    seen = []

    def respond(request):
        assert request.headers["x-goog-api-key"] == "test-key"
        assert "key" not in request.url.params
        seen.append(request.url.params.get("pageToken"))
        if len(seen) == 1:
            return httpx.Response(200, json={
                "models": [{"name": "models/test-text", "supportedGenerationMethods": ["generateContent"]}],
                "nextPageToken": "next-page",
            })
        return httpx.Response(200, json={
            "models": [{"name": "models/test-image", "supportedGenerationMethods": ["generateContent"]}],
        })

    gemini_transport(respond)
    health = gemini_provider().check_health()
    assert seen == [None, "next-page"]
    assert health["unavailable_configured_models"] == ["test-vision"]
    assert health["status"] == "reachable"


def test_brief_updates_existing_fields_and_corrects_invalid_json(gemini_transport, monkeypatch, caplog):
    monkeypatch.setenv("AI_TEXT_PROVIDER", "gemini_api")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_TEXT_MODEL", "test-text")
    monkeypatch.setattr("src.brief_parser.scrape_brand_context", lambda url: {
        "title": "Team", "description": "", "theme_color": "orange", "snippet": "Run club.",
    })
    requests = []
    caplog.set_level("INFO", logger="codai.providers")

    def respond(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if len(requests) == 1:
            return content({"text": '{"palette":{"bad":true}}'})
        return content({"text": '```json\n{"palette":"navy","text_to_include":"Run ```"}\n```'})

    gemini_transport(respond)
    brief = parse_brief("Change the palette to navy. https://example.com", DesignBrief(subject="Run Club", palette="orange"),
                        [{"role": "assistant", "content": "What colors?"}])
    assert brief.subject == "Run Club"
    assert brief.palette == "navy"
    assert brief.text_to_include == "Run ```"
    assert requests[0]["generationConfig"]["responseMimeType"] == "application/json"
    prompt = requests[0]["contents"][0]["parts"][0]["text"]
    assert "What colors?" in prompt and "Run club." in prompt
    assert "failed validation" in requests[1]["contents"][0]["parts"][0]["text"]
    records = [json.loads(record.message) for record in caplog.records if record.name == "codai.providers"]
    assert [(r["attempt_count"], r["error_classification"]) for r in records] == [(1, "invalid_json"), (2, None)]
    assert "test-key" not in caplog.text
    assert "Run Club" not in caplog.text


def test_invalid_json_correction_is_bounded(gemini_transport):
    response = Mock(side_effect=lambda request: content({"text": 'prefix {"palette":"navy"}'}))
    gemini_transport(response)
    with pytest.raises(ProviderError, match="invalid structured") as failure:
        gemini_provider().generate_structured_output([{"role": "user", "content": "Palette?"}], DesignBrief)
    assert failure.value.code == "invalid_json"
    assert response.call_count == 2


@pytest.mark.parametrize(("status", "code"), [(401, "authentication"), (403, "access_denied"), (404, "unavailable_model")])
def test_provider_access_errors_do_not_retry(gemini_transport, status, code):
    response = Mock(side_effect=lambda request: httpx.Response(status, json={"error": "sensitive details"}))
    gemini_transport(response)
    with pytest.raises(ProviderError) as failure:
        gemini_provider().generate_structured_output([{"role": "user", "content": "test"}], DesignBrief)
    assert failure.value.code == code
    assert "sensitive" not in str(failure.value)
    response.assert_called_once()


def test_missing_key_fails_before_network(gemini_transport):
    response = Mock()
    gemini_transport(response)
    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        gemini_provider(key=None).check_health()
    response.assert_not_called()


@pytest.mark.parametrize(("failure", "code"), [(httpx.ReadTimeout, "timeout"), (httpx.ConnectError, "network")])
def test_provider_transport_errors_are_classified(gemini_transport, failure, code):
    response = Mock(side_effect=failure("do not log raw transport exception"))
    gemini_transport(response)
    with pytest.raises(ProviderError) as error:
        gemini_provider().generate_text([{"role": "user", "content": "test"}])
    assert error.value.code == code
    assert "raw transport" not in str(error.value)
    response.assert_called_once()


def test_rate_limit_cools_down_across_clients(gemini_transport):
    response = Mock(side_effect=lambda request: httpx.Response(429, headers={"Retry-After": "10"}))
    gemini_transport(response)
    for _ in range(2):
        with pytest.raises(ProviderError) as error:
            gemini_provider().generate_image("A poster")
        assert error.value.code == "rate_limit"
        assert 1 <= error.value.retry_after <= 10
    response.assert_called_once()


def test_chat_exposes_provider_rate_limit(gemini_transport, monkeypatch):
    monkeypatch.setenv("AI_TEXT_PROVIDER", "gemini_api")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_TEXT_MODEL", "test-text")
    gemini_transport(lambda request: httpx.Response(429, headers={"Retry-After": "11"}))
    response = app_client().post("/api/chat", json={"session_id": "rate-limited", "message": "Create a poster"})
    assert response.status_code == 429 and response.headers["Retry-After"] == "11"
    assert response.json()["code"] == "rate_limit"


@pytest.mark.parametrize(("parts", "code"), [
    ([{"fileData": {"mimeType": "image/png", "fileUri": "https://example.com/picture.png"}}], "missing_image"),
    ([{"inlineData": {"mimeType": "image/png", "data": "invalid@@@"}}], "image_download"),
    ([{"inlineData": {"mimeType": "image/png", "data": "Z2FyYmFnZQ=="}}], "invalid_image"),
])
def test_invalid_images_do_not_become_success_or_mock(gemini_transport, monkeypatch, tmp_path, parts, code):
    gemini_transport(lambda request: content(*parts))
    monkeypatch.setattr(flux_client, "get_provider", lambda capability: gemini_provider())
    with pytest.raises(ProviderError) as failure:
        flux_client.generate_asset("A poster", output_dir=tmp_path / "output")
    assert failure.value.code == code
    assert not (tmp_path / "output").exists()


def test_image_dimensions_and_padding(gemini_transport, monkeypatch, tmp_path):
    def respond(request):
        payload = json.loads(request.content)
        assert payload["generationConfig"]["imageConfig"] == {"aspectRatio": "1:1"}
        assert "original image" in payload["contents"][0]["parts"][0]["text"]
        return content(image_part())

    gemini_transport(respond)
    monkeypatch.setattr(flux_client, "get_provider", lambda capability: gemini_provider())
    asset = flux_client.generate_asset("A classroom poster", output_dir=tmp_path, aspect_ratio="1:1")
    assert asset.info.source == "generated"
    assert (asset.info.original_width, asset.info.original_height) == (13, 8)
    assert asset.info.parameters["postprocessing"] == "aspect_ratio_padding"
    with Image.open(asset.path) as result:
        assert result.size == (13, 13)
        assert result.getpixel((6, 6)) == (0, 0, 255)


def test_parallel_variations_are_serialized(gemini_transport, monkeypatch, tmp_path):
    active = 0
    peak = 0
    guard = threading.Lock()
    generate_asset = flux_client.generate_asset

    def respond(request):
        nonlocal active, peak
        with guard:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with guard:
            active -= 1
        return content(image_part())

    gemini_transport(respond)
    monkeypatch.setattr(flux_client, "get_provider", lambda capability: gemini_provider())
    monkeypatch.setattr(flux_client, "generate_asset", lambda prompt, **kwargs: generate_asset(
        prompt, output_dir=tmp_path / "images", **kwargs,
    ))
    assets = asyncio.run(flux_client.generate_assets_async(["Concept A", "Concept B"]))
    assert len({asset.path for asset in assets}) == 2
    assert peak == 1


def hold_slot(ready: Path, release: Path):
    with inference_slot(2):
        ready.touch()
        deadline = time.monotonic() + 5
        while not release.exists() and time.monotonic() < deadline:
            time.sleep(0.02)


@pytest.mark.skipif(os.name != "posix", reason="The local coordinator uses POSIX file locking")
def test_inference_slot_coordinates_distinct_processes(gemini_transport, tmp_path):
    ready = tmp_path / "ready"
    release = tmp_path / "release"
    worker = multiprocessing.get_context("fork").Process(target=hold_slot, args=(ready, release))
    worker.start()
    try:
        deadline = time.monotonic() + 3
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert ready.exists()
        with pytest.raises(ProviderError) as failure, inference_slot(0.05):
            pytest.fail("Entered a slot held by another process")
        assert failure.value.code == "busy"
    finally:
        release.touch()
        worker.join(6)
        if worker.is_alive():
            worker.terminate()
            worker.join(2)
    assert worker.exitcode == 0
    with inference_slot(0.05):
        pass


def test_edit_persists_new_private_version_with_provenance(gemini_transport, monkeypatch, tmp_path):
    monkeypatch.setenv("AI_IMAGE_PROVIDER", "gemini_api")
    monkeypatch.setenv("GEMINI_IMAGE_MODEL", "test-image")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("CODAI_PROJECT_DB", str(tmp_path / "projects.db"))
    monkeypatch.setenv("CODAI_UPLOAD_DIR", str(tmp_path / "uploads"))
    original = png("white")
    project = project_store.create_project("Color study", "branding", {"constraints": ["Keep the logo"]})
    project_id, token = project["id"], project["access_token"]
    first = project_store.add_version(project_id, token, original, "source.png", "Initial", "")
    item = project_store.add_revision_item(project_id, token, first["id"], "owner", "selected", "Use a blue background", "")
    dismissed = project_store.add_revision_item(project_id, token, first["id"], "owner", "excluded", "Remove the logo", "")
    project_store.decide_revision_item(project_id, item["id"], token, "accepted", "Use a blue background")
    project_store.decide_revision_item(project_id, dismissed["id"], token, "dismissed", "Remove the logo")
    endpoint = f"/api/projects/{project_id}/versions/{first['id']}/regenerate"

    def respond(request):
        parts = json.loads(request.content)["contents"][0]["parts"]
        assert base64.b64decode(parts[0]["inlineData"]["data"]) == original
        assert "Keep the logo" in parts[1]["text"]
        assert "Use a blue background" in parts[1]["text"]
        assert "Remove the logo" not in parts[1]["text"]
        return content(image_part())

    transport = Mock(side_effect=respond)
    gemini_transport(transport)
    client = app_client()
    assert client.post(endpoint, json={"mode": "edit"}, headers={"X-Project-Token": "bad"}).status_code == 404
    transport.assert_not_called()
    headers = {"X-Project-Token": token}
    gemini_transport(lambda request: content({"text": "No image."}))
    failed = client.post(endpoint, json={"mode": "edit"}, headers=headers)
    assert failed.status_code == 502 and failed.json()["code"] == "missing_image"
    assert project_store.get_project(project_id, token)["current_version"] == 1
    assert len(list((tmp_path / "uploads").iterdir())) == 1

    gemini_transport(transport)
    saved = client.post(endpoint, json={"mode": "edit"}, headers=headers)
    assert saved.status_code == 201, saved.text
    version = saved.json()
    assert version["version_number"] == 2
    assert version["generation"]["model"] == "test-image"
    assert version["source_version_id"] == first["id"]
    versions = client.get(f"/api/projects/{project_id}", headers=headers).json()["versions"]
    assert versions[0]["source_version_id"] == versions[1]["id"]
    original_file = client.get(f"/api/projects/{project_id}/versions/{first['id']}/image", headers=headers)
    assert original_file.content == original
    edited_file = client.get(f"/api/projects/{project_id}/versions/{version['id']}/image", headers=headers)
    assert edited_file.headers["cache-control"] == "private, no-store"
    assert edited_file.content != original
    transport.assert_called_once()


def test_replay_mock_and_huggingface_provider_switch(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_DEMO_MODE", "true")
    monkeypatch.setenv("AI_IMAGE_PROVIDER", "replay")
    source = tmp_path / "library"
    source.mkdir()
    fixture = source / "lesson.png"
    fixture.write_bytes(png("purple"))
    monkeypatch.setenv("AI_REPLAY_DIR", str(source))
    asset = flux_client.generate_asset("Lesson", output_dir=tmp_path / "outputs")
    assert asset.info.source == "prerecorded"
    assert fixture.read_bytes() == png("purple")
    assert load_settings().max_batch_rows == 3

    monkeypatch.setenv("AI_IMAGE_PROVIDER", "mock")
    assert flux_client.generate_asset("Lesson", output_dir=tmp_path / "outputs").info.source == "mock"

    monkeypatch.setenv("AI_IMAGE_PROVIDER", "huggingface")
    monkeypatch.setenv("HF_TOKEN", "fake")
    mock_client = Mock()
    mock_client.return_value.text_to_image.return_value = Image.new("RGB", (10, 10))
    monkeypatch.setattr("src.providers.huggingface_provider.InferenceClient", mock_client)
    assert flux_client.generate_asset("Lesson", output_dir=tmp_path / "outputs").info.provider == "huggingface"
    mock_client.return_value.text_to_image.assert_called_once_with(
        prompt="Lesson", model="black-forest-labs/FLUX.1-schnell",
    )

    monkeypatch.setenv("AI_IMAGE_PROVIDER", "gemini_web")
    with pytest.raises(ProviderError, match="Gemini Web is unavailable"):
        get_provider("image")


def test_vision_upload_and_scores(gemini_transport, monkeypatch):
    monkeypatch.setenv("AI_VISION_PROVIDER", "gemini_api")
    monkeypatch.setenv("GEMINI_VISION_MODEL", "test-vision")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    def respond(request):
        payload = json.loads(request.content)
        items = payload["contents"][0]["parts"]
        assert "building-code" in items[0]["text"]
        assert base64.b64decode(items[1]["inlineData"]["data"]) == png()
        return content({"text": json.dumps({
            "summary": "A simple sketch", "current_state": "Draft",
            "visual_observations": ["A blue field"], "requirement_checks": [],
            "feedback": [{"priority": "high", "suggestion": "Label rooms", "reason": "Navigation"}],
            "supplied_views": [], "constraints_provided": [], "unknowns": ["Scale"],
            "limitations": [], "design_issues": ["Labels missing"],
            "evaluation_scores": {"hierarchy": 2, "readability": 3, "composition": 3},
        })})

    gemini_transport(respond)
    review = review_design_image(png(), "image/png", "house_layout", "")
    assert review.evaluation_scores.readability == 3
    assert review.evaluation_scores.requirement_fit is None
    assert "Labels missing" in review.design_issues
    assert any("not professional approval" in item for item in review.limitations)


def test_local_text_provider_uses_loopback_and_validates_response(monkeypatch):
    monkeypatch.setenv("AI_TEXT_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_PORT", "11435")
    monkeypatch.setenv("OLLAMA_MODEL", "local-test-model")
    original_client = httpx.Client

    def respond(request):
        assert str(request.url) == "http://127.0.0.1:11435/api/chat"
        body = json.loads(request.content)
        assert body["model"] == "local-test-model"
        assert body["format"] == "json"
        assert body["stream"] is False
        return httpx.Response(200, json={"message": {"content": '{"subject":"School fair"}'}})

    monkeypatch.setattr("src.providers.local_provider.httpx.Client", lambda **kwargs: original_client(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    assert parse_brief("Design a poster for the school fair", DesignBrief()).subject == "School fair"


def test_classroom_batch_limit_is_checked_before_generation(monkeypatch):
    monkeypatch.setenv("AI_DEMO_MODE", "true")
    monkeypatch.setenv("AI_IMAGE_PROVIDER", "mock")
    inference = Mock()
    monkeypatch.setattr("src.batch_agent.generate_asset", inference)
    response = app_client().post("/api/agent/batch", files={
        "file": ("designs.csv", b"subject\none\ntwo\nthree\nfour\n", "text/csv"),
    })
    assert response.status_code == 422
    assert response.json()["detail"] == "Batch generation is limited to 3 rows."
    inference.assert_not_called()


def test_studio_exports_require_a_studio_asset(tmp_path, monkeypatch):
    studio = tmp_path / "outputs"
    studio.mkdir()
    monkeypatch.setattr(api_routes, "OUTPUT_DIR", studio)
    private = tmp_path / "private.png"
    private.write_bytes(png())
    response = app_client().post("/api/action/text-overlay", json={
        "image_path": str(private),
        "heading": "Classroom poster",
    })
    assert response.status_code == 404
    assert private.read_bytes() == png()
