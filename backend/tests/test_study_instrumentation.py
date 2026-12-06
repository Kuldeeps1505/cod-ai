import os
import sys
from io import BytesIO

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from src import api_routes, project_store
from src.schemas import DesignBrief
from src.design_review import DesignReview


def study_client(monkeypatch, tmp_path):
    monkeypatch.setenv("CODAI_PROJECT_DB", str(tmp_path / "study.db"))
    monkeypatch.setenv("CODAI_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CODAI_STUDY_MODE", "true")
    monkeypatch.setenv("CODAI_SOFTWARE_COMMIT", "test-commit")
    app = FastAPI()
    app.include_router(api_routes.router, prefix="/api")
    return TestClient(app)


def start_trial(client, condition="A", session_id="study-session"):
    response = client.post(
        "/api/study/trials",
        json={
            "participant_pseudonym": "SYNTHETIC-P-TEST",
            "session_id": session_id,
            "condition": condition,
            "task_id": "SYNTHETIC-TASK-TEST",
            "task_set": "X",
            "period": 1,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_study_direct_generation_records_and_gates_provider_output(monkeypatch, tmp_path):
    client = study_client(monkeypatch, tmp_path)
    trial = start_trial(client)

    async def fake_generate(prompt, count):
        assert prompt == "A direct prompt"
        assert count == 2
        return [
            {
                "image_path": str(tmp_path / f"output-{index}.png"),
                "provider_status": "success",
                "mock_flag": False,
            }
            for index in range(count)
        ]

    monkeypatch.setattr(
        "src.flux_client.generate_image_repeats_with_status_async",
        fake_generate,
    )
    generated = client.post(
        "/api/study/direct-generate",
        json={"trial_id": trial["trial_id"], "prompt": "A direct prompt"},
    )
    assert generated.status_code == 200
    outputs = generated.json()["images"]
    assert len(outputs) == 2
    assert [item["study_output_id"] for item in outputs]

    accepted = client.post(
        f"/api/study/trials/{trial['trial_id']}/accept",
        json={"output_id": outputs[1]["study_output_id"]},
    )
    assert accepted.status_code == 200
    assert accepted.json()["v"] is True

    stored = project_store.get_study_trial(trial["trial_id"])
    assert stored["parser_mode"] == "not_applicable"
    assert stored["attempts"] == 2
    assert stored["provider_status"] == "success"
    assert stored["mock_flag"] is False
    assert stored["g_prov"] and stored["g_real"] and stored["g_log"]


def test_mock_generation_fails_validity_gate(monkeypatch, tmp_path):
    client = study_client(monkeypatch, tmp_path)
    trial = start_trial(client)

    async def fake_generate(prompt, count):
        return [
            {
                "image_path": str(tmp_path / "mock.png"),
                "provider_status": "failure",
                "mock_flag": True,
            }
        ]

    monkeypatch.setattr(
        "src.flux_client.generate_image_repeats_with_status_async",
        fake_generate,
    )
    generated = client.post(
        "/api/study/direct-generate",
        json={"trial_id": trial["trial_id"], "prompt": "SYNTHETIC test prompt"},
    )
    output_id = generated.json()["images"][0]["study_output_id"]
    accepted = client.post(
        f"/api/study/trials/{trial['trial_id']}/accept",
        json={"output_id": output_id},
    )
    assert accepted.status_code == 200
    assert accepted.json()["g_prov"] is False
    assert accepted.json()["g_real"] is False
    assert accepted.json()["v"] is False


def test_condition_b_requires_review_before_acceptance(monkeypatch, tmp_path):
    client = study_client(monkeypatch, tmp_path)
    trial = start_trial(client, condition="B")
    output_directory = tmp_path / "backend" / "outputs"
    output_directory.mkdir(parents=True)
    monkeypatch.setattr(
        api_routes,
        "__file__",
        str(tmp_path / "backend" / "src" / "api_routes.py"),
    )
    image = Image.new("RGB", (4, 4), color="white")
    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")

    async def fake_generate(prompt, count):
        generated = []
        for index in range(count):
            image_path = output_directory / f"SYNTHETIC-b-{index}.png"
            image_path.write_bytes(image_bytes.getvalue())
            generated.append({
                "image_path": str(image_path),
                "provider_status": "success",
                "mock_flag": False,
            })
        return generated

    monkeypatch.setattr(
        "src.api_routes.parse_brief_with_mode",
        lambda message, brief: (DesignBrief(subject="Study design"), "llm"),
    )
    monkeypatch.setattr(api_routes, "get_next_question", lambda brief: None)
    monkeypatch.setattr(
        "src.flux_client.generate_image_repeats_with_status_async",
        fake_generate,
    )
    response = client.post(
        "/api/chat",
        json={
            "session_id": trial["session_id"],
            "trial_id": trial["trial_id"],
            "message": "Study brief",
        },
    )
    assert response.status_code == 200
    output_id = response.json()["study_output_ids"][0]
    assert project_store.get_study_trial(trial["trial_id"])["parser_mode"] == "llm"

    blocked = client.post(
        f"/api/study/trials/{trial['trial_id']}/accept",
        json={"output_id": output_id},
    )
    assert blocked.status_code == 409

    project = project_store.create_project("SYNTHETIC study project", "branding", {})
    saved_version = client.post(
        f"/api/study/trials/{trial['trial_id']}/save-version",
        json={"output_id": output_id, "project_id": project["id"]},
        headers={"X-Project-Token": project["access_token"]},
    )
    assert saved_version.status_code == 200
    version_id = saved_version.json()["id"]
    assert saved_version.json()["original_filename"] == "SYNTHETIC-b-0.png"
    monkeypatch.setattr(
        api_routes,
        "review_design_image",
        lambda *args: DesignReview(
            summary="SYNTHETIC review",
            current_state="SYNTHETIC current state",
            visual_observations=["SYNTHETIC observation"],
            requirement_checks=[],
            feedback=[{
                "priority": "low",
                "suggestion": "SYNTHETIC suggestion",
                "reason": "SYNTHETIC reason",
            }],
            supplied_views=[],
            constraints_provided=[],
            unknowns=[],
            limitations=[],
        ),
    )
    review_response = client.post(
        f"/api/projects/{project['id']}/versions/{version_id}/review",
        headers={"X-Project-Token": project["access_token"]},
    )
    assert review_response.status_code == 200

    mismatched_output = client.post(
        f"/api/study/trials/{trial['trial_id']}/accept",
        json={"output_id": response.json()["study_output_ids"][1]},
    )
    assert mismatched_output.status_code == 409

    accepted = client.post(
        f"/api/study/trials/{trial['trial_id']}/accept",
        json={"output_id": output_id},
    )
    assert accepted.status_code == 200
    assert accepted.json()["v"] is True
    assert project_store.get_study_trial(trial["trial_id"])["accepted_output_id"] == output_id
    duplicate_accept = client.post(
        f"/api/study/trials/{trial['trial_id']}/accept",
        json={"output_id": output_id},
    )
    assert duplicate_accept.status_code == 409


def test_study_mode_blocks_output_tools_and_is_opt_in(monkeypatch, tmp_path):
    client = study_client(monkeypatch, tmp_path)
    assert client.post("/api/agent/refine", json={"prompt": "test"}).status_code == 404
    assert client.post(
        "/api/action/text-overlay",
        json={"image_path": "test.png", "heading": "test"},
    ).status_code == 404
    assert client.get("/api/drive/status").status_code == 404
    assert client.post(
        "/api/projects/test/review-links",
        json={"version_id": "SYNTHETIC-version"},
        headers={"X-Project-Token": "SYNTHETIC-token"},
    ).status_code == 404

    monkeypatch.setenv("CODAI_STUDY_MODE", "false")
    assert client.post(
        "/api/study/trials",
        json={
            "participant_pseudonym": "SYNTHETIC-P-TEST",
            "session_id": "s",
            "condition": "A",
            "task_id": "SYNTHETIC-task",
            "task_set": "X",
            "period": 1,
        },
    ).status_code == 404


def test_non_study_chat_response_shape_is_unchanged(monkeypatch, tmp_path):
    client = study_client(monkeypatch, tmp_path)
    monkeypatch.setenv("CODAI_STUDY_MODE", "false")
    monkeypatch.setattr(
        api_routes,
        "parse_brief_with_mode",
        lambda message, brief: (DesignBrief(subject="SYNTHETIC design"), "llm"),
    )
    monkeypatch.setattr(api_routes, "get_next_question", lambda brief: None)

    async def fake_generate(prompt, count):
        return [str(tmp_path / "SYNTHETIC-output.png") for _ in range(count)]

    monkeypatch.setattr(
        "src.flux_client.generate_image_variations_async",
        fake_generate,
    )
    response = client.post(
        "/api/chat",
        json={"session_id": "SYNTHETIC-normal-session", "message": "SYNTHETIC brief"},
    )

    assert response.status_code == 200
    assert set(response.json()) == {
        "session_id",
        "reply",
        "is_complete",
        "brief",
        "generated_image_url",
        "generated_image_urls",
    }
