from PIL import Image

from src import flux_client
from src.brief_parser import parse_brief
from src.prompt_enricher import enrich_prompt, image_dimensions
from src.schemas import DesignBrief


def test_multi_turn_explicit_patch_preserves_other_fields(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    initial = parse_brief(
        'A minimalist blue portrait poster for a gallery. Include "Opening Night".', DesignBrief()
    )
    update = parse_brief("Change it to a vintage red design.", initial)
    assert update.subject == initial.subject
    assert update.use_case == "poster"
    assert update.style == "vintage" and update.palette == "red"
    assert update.text_to_include == "Opening Night"
    assert image_dimensions(update) == (576, 1024)
    assert parse_brief("Remove the text.", update).text_to_include is None


def test_prompt_uses_dimensions_platform_and_brand():
    brief = DesignBrief(
        aspect_ratio="4:5",
        target_platform="Instagram",
        brand_requirements="Cobalt",
        text_to_include="Exact text",
    )
    assert image_dimensions(brief) == (768, 960)
    assert "Instagram" in enrich_prompt(brief)
    assert "Cobalt" in enrich_prompt(brief)
    assert "Exact text" not in enrich_prompt(brief)


def test_provider_failure_is_not_mocked(signed_in, monkeypatch):
    monkeypatch.setenv("AI_IMAGE_MODE", "provider")
    response = signed_in.post("/api/chat", json={"session_id": "missing", "message": "Minimalist red poster"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AI_PROVIDER_UNAVAILABLE"


def test_provider_gets_requested_dimensions_and_seed(monkeypatch):
    from src.assets import operation_directory

    def fake_client(**kwargs):
        class Client:
            def text_to_image(self, **args):
                assert args["width"] == 1024 and args["height"] == 576 and args["seed"] == 12
                return Image.new("RGB", (args["width"], args["height"]))

        return Client()

    monkeypatch.setenv("HF_TOKEN", "unit-test-value")
    monkeypatch.setattr(flux_client, "InferenceClient", fake_client)
    with operation_directory():
        path = flux_client.generate_image_flux("poster", width=1024, height=576, seed=12)
        with Image.open(path) as image:
            assert image.size == (1024, 576)


def test_batch_rejects_malformed_and_oversized_inputs(signed_in, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_BATCH", "100")
    path = "/api/agent/batch"
    for body in (b"subject\n", b"subject\n\xff", b"subject\nitem,excess", b'subject\n"unfinished'):
        assert signed_in.post(path, files={"file": ("x.csv", body)}).status_code == 422
    assert signed_in.post(path, files={"file": ("x.csv", b"a" * (128 * 1024 + 1))}).status_code == 413
