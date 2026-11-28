import os
import sys
from io import BytesIO

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from PIL import Image

from migrate_sqlite_to_postgres import migrate
from src import operations, project_store
from src.database import migrate as migrate_schema
from src.design_review import DesignReview


def png_bytes(color="white"):
    image = Image.new("RGB", (12, 8), color=color)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def set_test_storage(monkeypatch, tmp_path):
    monkeypatch.setenv("CODAI_PROJECT_DB", str(tmp_path / "projects.db"))
    monkeypatch.setenv("CODAI_UPLOAD_DIR", str(tmp_path / "uploads"))
    migrate_schema()


def test_project_store_persists_versions_and_requires_capability_token(monkeypatch, tmp_path):
    set_test_storage(monkeypatch, tmp_path)
    project = project_store.create_project(
        "Apartment layout",
        "house_layout",
        {"requirements": ["2 bedrooms"], "constraints": ["east-facing"]},
    )

    first = project_store.add_version(
        project["id"], project["access_token"], png_bytes(), "plan.png", "First draft", "Initial layout"
    )
    second = project_store.add_version(
        project["id"], project["access_token"], png_bytes("blue"), "rev.png", "Revision", "Moved kitchen"
    )
    assert first is not None and second is not None
    assert first["version_number"] == 1
    assert second["version_number"] == 2

    stored = project_store.get_project(project["id"], project["access_token"])
    assert stored is not None
    assert stored["current_version"] == 2
    assert [version["label"] for version in stored["versions"]] == ["Revision", "First draft"]
    assert stored["brief"]["constraints"] == ["east-facing"]
    assert project_store.get_project(project["id"], "wrong-token") is None
    assert project_store.get_version_asset(project["id"], first["id"], "wrong-token") is None

    assets = [
        project_store.get_version_asset(project["id"], version["id"], project["access_token"])
        for version in stored["versions"]
    ]
    assert all(asset and os.path.isfile(asset[0]) for asset in assets)
    assert project_store.delete_project(project["id"], project["access_token"])
    assert project_store.get_project(project["id"], project["access_token"]) is None
    assert all(not os.path.exists(asset[0]) for asset in assets if asset)


def test_project_api_creates_updates_uploads_and_deletes(monkeypatch, signed_in, browser):
    client = signed_in

    created_response = client.post(
        "/api/projects",
        json={"title": "Logo", "category": "branding", "brief": {}},
    )
    assert created_response.status_code == 200
    project = created_response.json()
    assert "access_token" not in project
    headers = {}

    forbidden = browser.get(f"/api/projects/{project['id']}")
    assert forbidden.status_code == 401

    updated = client.put(
        f"/api/projects/{project['id']}",
        headers=headers,
        json={
            "title": "Coffee brand",
            "category": "branding",
            "brief": {
                "intended_use": "Cafe logo",
                "audience": "Local customers",
                "requirements": ["Bean Bliss"],
                "constraints": ["Two colors"],
                "assumptions": [],
                "unknowns": ["Trademark status"],
                "style_direction": "Minimal",
            },
        },
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Coffee brand"

    uploaded = client.post(
        f"/api/projects/{project['id']}/versions",
        headers=headers,
        files={"file": ("logo.png", png_bytes(), "image/png")},
        data={"label": "First concept", "change_notes": "Initial logo"},
    )
    assert uploaded.status_code == 200
    version = uploaded.json()
    fetched = client.get(
        f"/api/projects/{project['id']}/versions/{version['id']}/image",
        headers=headers,
    )
    assert fetched.status_code == 200
    assert fetched.headers["content-type"] == "image/png"

    review = DesignReview.model_validate(
        {
            "summary": "A wordmark concept.",
            "current_state": "An early draft.",
            "visual_observations": ["The brand name is visible."],
            "requirement_checks": [],
            "feedback": [
                {
                    "priority": "low",
                    "suggestion": "Test at small sizes.",
                    "reason": "Small-size legibility is unknown.",
                }
            ],
            "supplied_views": ["single logo lockup"],
            "constraints_provided": ["Two colors"],
            "unknowns": [],
            "limitations": [],
        }
    )
    monkeypatch.setattr(operations, "review_design_image", lambda *args: review)
    reviewed = client.post(
        f"/api/projects/{project['id']}/versions/{version['id']}/review",
        headers=headers,
    )
    assert reviewed.status_code == 200

    shared_link = client.post(
        f"/api/projects/{project['id']}/review-links",
        headers=headers,
        json={"version_id": version["id"]},
    )
    assert shared_link.status_code == 200
    review_url = shared_link.json()["url_path"]
    share_token = review_url.rsplit("/", 1)[-1]
    public_review = client.get(f"/api/reviews/{share_token}")
    assert public_review.status_code == 200
    assert public_review.json()["project_title"] == "Coffee brand"
    assert client.get(f"/api/reviews/{share_token}/image").status_code == 200
    feedback_response = client.post(
        f"/api/reviews/{share_token}/feedback",
        json={
            "reviewer_name": "Guest",
            "clarity": 4,
            "usability": 3,
            "requirement_fit": 4,
            "visual_appeal": 5,
            "comment": "Try a smaller icon too.",
        },
    )
    assert feedback_response.status_code == 201
    project_with_feedback = client.get(f"/api/projects/{project['id']}", headers=headers).json()
    assert project_with_feedback["versions"][0]["feedback"][0]["reviewer_name"] == "Guest"

    revision_response = client.post(
        f"/api/projects/{project['id']}/revision-items/sync",
        headers=headers,
        json={},
    )
    assert revision_response.status_code == 200
    revision_items = revision_response.json()["items"]
    assert {item["source_type"] for item in revision_items} == {"ai_suggestion", "reviewer_feedback"}
    accepted_item = next(item for item in revision_items if item["source_type"] == "reviewer_feedback")
    decision_response = client.put(
        f"/api/projects/{project['id']}/revision-items/{accepted_item['id']}",
        headers=headers,
        json={"decision": "accepted", "instruction": "Add a small-icon variant."},
    )
    assert decision_response.status_code == 200
    assert decision_response.json()["final_instruction"] == "Add a small-icon variant."

    revoked = client.delete(
        f"/api/projects/{project['id']}/review-links/{shared_link.json()['id']}",
        headers=headers,
    )
    assert revoked.status_code == 200
    assert client.get(f"/api/reviews/{share_token}").status_code == 404
    assert (
        client.post(
            f"/api/reviews/{share_token}/feedback",
            json={
                "reviewer_name": "",
                "clarity": 3,
                "usability": 3,
                "requirement_fit": 3,
                "visual_appeal": 3,
                "comment": "",
            },
        ).status_code
        == 404
    )

    refreshed = client.get(f"/api/projects/{project['id']}", headers=headers).json()
    assert refreshed["versions"][0]["review"]["summary"] == "A wordmark concept."
    assert refreshed["versions"][0]["feedback"][0]["comment"] == "Try a smaller icon too."

    deleted = client.delete(f"/api/projects/{project['id']}", headers=headers)
    assert deleted.status_code == 200
    assert client.get(f"/api/projects/{project['id']}", headers=headers).status_code == 404


def test_review_link_rate_limit(monkeypatch, tmp_path):
    set_test_storage(monkeypatch, tmp_path)
    project = project_store.create_project("Plan", "house_layout", {})
    version = project_store.add_version(
        project["id"], project["access_token"], png_bytes(), "plan.png", "Draft", ""
    )
    assert version is not None
    link = project_store.create_review_link(project["id"], version["id"], project["access_token"])
    assert link is not None
    feedback = {
        "reviewer_name": "",
        "clarity": 3,
        "usability": 3,
        "requirement_fit": 3,
        "visual_appeal": 3,
        "comment": "",
    }
    for _ in range(20):
        project_store.add_reviewer_feedback(link["token"], feedback)
    with pytest.raises(OverflowError, match="hourly feedback limit"):
        project_store.add_reviewer_feedback(link["token"], feedback)


def test_sqlite_migration_preserves_projects_versions_links_and_uploads(monkeypatch, tmp_path):
    source_db = tmp_path / "legacy" / "projects.db"
    source_uploads = tmp_path / "legacy" / "uploads"
    destination_db = tmp_path / "postgres-test-adapter.db"
    destination_uploads = tmp_path / "postgres-uploads"
    monkeypatch.setenv("CODAI_PROJECT_DB", str(source_db))
    monkeypatch.setenv("CODAI_UPLOAD_DIR", str(source_uploads))
    migrate_schema()
    project = project_store.create_project("Legacy plan", "house_layout", {"requirements": ["2 rooms"]})
    version = project_store.add_version(
        project["id"], project["access_token"], png_bytes(), "legacy.png", "Old plan", "Original"
    )
    assert version is not None
    link = project_store.create_review_link(project["id"], version["id"], project["access_token"])
    assert link is not None

    monkeypatch.setenv("CODAI_PROJECT_DB", str(destination_db))
    monkeypatch.setenv("CODAI_UPLOAD_DIR", str(destination_uploads))
    counts = migrate(source_db, source_uploads, copy_uploads=True)

    assert counts["projects"] == 1
    assert counts["project_versions"] == 1
    assert counts["review_links"] == 1
    migrated = project_store.get_project(project["id"], project["access_token"])
    assert migrated is not None
    assert migrated["versions"][0]["id"] == version["id"]
    assert migrated["versions"][0]["active_review_link"]["id"] == link["id"]
    asset = project_store.get_version_asset(project["id"], version["id"], project["access_token"])
    assert asset is not None and os.path.isfile(asset[0])


def test_legacy_importer_refuses_account_owned_database(monkeypatch, tmp_path):
    from src.identity import register

    set_test_storage(monkeypatch, tmp_path)
    register("legacy-guard@example.com", "temporary test password", "Guard")
    source = tmp_path / "projects.db"
    destination = tmp_path / "untouched.db"
    monkeypatch.setenv("CODAI_PROJECT_DB", str(destination))
    with pytest.raises(RuntimeError, match="account-owned"):
        migrate(source, tmp_path / "uploads", copy_uploads=False)
    assert not destination.exists()


def test_legacy_importer_preserves_existing_version_file(monkeypatch, tmp_path):
    set_test_storage(monkeypatch, tmp_path)
    source = tmp_path / "projects.db"
    project = project_store.create_project("Legacy version", "general", {})
    version = project_store.add_version(
        project["id"], project["access_token"], png_bytes(), "design.png", "", ""
    )
    path = project_store.get_version_asset(project["id"], version["id"], project["access_token"])[0]
    destination = tmp_path / "recovery-uploads"
    destination.mkdir()
    conflict = destination / os.path.basename(path)
    conflict.write_bytes(b"existing bytes")
    monkeypatch.setenv("CODAI_PROJECT_DB", str(tmp_path / "destination.db"))
    monkeypatch.setenv("CODAI_UPLOAD_DIR", str(destination))
    with pytest.raises(RuntimeError, match="different file"):
        migrate(source, tmp_path / "uploads", copy_uploads=True)
    assert conflict.read_bytes() == b"existing bytes"
    assert project_store.get_project(project["id"], project["access_token"]) is None
