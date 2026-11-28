import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from PIL import Image

from src import operations
from src.design_review import DesignReview, review_design_image


def review_payload():
    return {
        "summary": "A compact home layout with a central living area.",
        "current_state": "The uploaded image appears to show a top-down floor plan.",
        "visual_observations": ["Several enclosed rooms are visible."],
        "requirement_checks": [],
        "feedback": [
            {
                "priority": "medium",
                "suggestion": "Label the rooms.",
                "reason": "Room labels would make the plan easier to interpret.",
            }
        ],
        "supplied_views": ["top-down plan"],
        "constraints_provided": [],
        "unknowns": ["Room dimensions are not provided."],
        "limitations": [],
    }


def test_review_design_image_sends_image_and_validates_model_output(monkeypatch):
    payload = review_payload()

    class FakeClient:
        def __init__(self, token, timeout):
            assert token == "test-token"

        def chat_completion(self, **kwargs):
            content = kwargs["messages"][0]["content"]
            assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
            assert "house_layout" in content[0]["text"]
            assert "2 bedrooms" in content[0]["text"]
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
            )

    monkeypatch.setenv("HF_TOKEN", "test-token")
    monkeypatch.setattr("src.design_review.InferenceClient", FakeClient)

    review = review_design_image(b"image-bytes", "image/png", "house_layout", "2 bedrooms")

    assert isinstance(review, DesignReview)
    assert review.supplied_views == ["top-down plan"]
    assert any("not professional approval" in item for item in review.limitations)


def test_review_design_image_requires_provider_configuration(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="configure HF_TOKEN"):
        review_design_image(b"image-bytes", "image/png", "general", "")


def test_upload_review_persists_valid_image_and_returns_review(monkeypatch, signed_in):
    client = signed_in
    review = DesignReview.model_validate(review_payload())
    monkeypatch.setattr(operations, "review_design_image", lambda *args: review)

    image = Image.new("RGB", (8, 8), color="white")
    from io import BytesIO

    image_buffer = BytesIO()
    image.save(image_buffer, format="PNG")

    response = client.post(
        "/api/design/review",
        files={"file": ("floor-plan.png", image_buffer.getvalue(), "image/png")},
        data={"category": "house_layout", "brief": "2 bedrooms"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["review"]["summary"] == review.summary
    assert len(result["design_id"]) == 32

    stored = client.get(f"/api/assets/{result['design_id']}")
    assert stored.status_code == 200
    assert stored.content == image_buffer.getvalue()


def test_upload_review_rejects_non_image_data(signed_in):
    client = signed_in

    response = client.post(
        "/api/design/review",
        files={"file": ("design.png", b"not an image", "image/png")},
        data={"category": "general", "brief": ""},
    )

    assert response.status_code == 422
