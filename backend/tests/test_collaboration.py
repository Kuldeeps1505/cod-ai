from conftest import make_client
from test_project_store import png_bytes


def test_brand_kit_is_scoped_and_reusable(application, signed_in):
    other = make_client(application, "brand-other@example.com")
    kit = signed_in.post(
        "/api/v1/brand-kits",
        json={
            "name": "Launch",
            "palette": ["#0123ab"],
            "guidelines": "Use open space.",
        },
    ).json()
    assert other.get("/api/v1/brand-kits").json() == []
    body = {"title": "Launch", "category": "branding", "brand_kit_id": kit["id"]}
    assert other.post("/api/v1/projects", json=body).status_code == 404
    project = signed_in.post("/api/v1/projects", json=body).json()
    assert project["brand_kit_id"] == kit["id"]
    response = signed_in.post(
        "/api/v1/chat",
        json={
            "session_id": project["id"],
            "project_id": project["id"],
            "message": "Minimalist red poster",
        },
    )
    assert response.status_code == 200
    assert "#0123ab" in response.json()["brief"]["brand_requirements"]


def test_version_annotations_approvals_and_editor_conflicts(application, signed_in):
    other = make_client(application, "editor-other@example.com")
    project = signed_in.post("/api/v1/projects", json={"title": "Design", "category": "branding"}).json()
    path = f"/api/v1/projects/{project['id']}"
    version = signed_in.post(path + "/versions", files={"file": ("image.png", png_bytes())}).json()
    project_version = path + "/versions/" + version["id"]
    annotation = {"x": 0.6, "y": 0.1, "comment": "Tighten the spacing."}
    assert other.post(project_version + "/annotations", json=annotation).status_code == 404
    assert signed_in.post(project_version + "/annotations", json=annotation).status_code == 201
    assert signed_in.put(project_version + "/approval", json={"decision": "approved"}).status_code == 200
    collaboration = signed_in.get(project_version + "/collaboration").json()
    assert collaboration["annotations"][0]["comment"] == annotation["comment"]
    assert collaboration["approvals"][0]["decision"] == "approved"
    editor = {"document": {"width": 500, "height": 500, "layers": []}, "expected_revision": 0}
    assert other.put(path + "/editor", json=editor).status_code == 404
    assert signed_in.put(path + "/editor", json=editor).json()["revision"] == 1
    assert signed_in.put(path + "/editor", json=editor).status_code == 409


def test_variant_preferences_are_private(application, signed_in):
    other = make_client(application, "comparison-other@example.com")
    comparison = signed_in.post("/api/v1/agent/ab-test", json={"prompt": "A coffee poster"})
    assert comparison.status_code == 200
    group = comparison.json()["group_id"]
    payload = {"preference": "variant_b", "comment": "Better hierarchy."}
    assert other.put(f"/api/v1/variant-groups/{group}/preference", json=payload).status_code == 404
    assert signed_in.put(f"/api/v1/variant-groups/{group}/preference", json=payload).status_code == 200
    assert signed_in.get("/api/v1/variant-groups").json()[0]["preference"] == "variant_b"
