from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

from conftest import make_client
from PIL import Image

from src import job_store, operations, usage
from src.database import database
from src.errors import ApiError
from src.job_runner import run_job

MESSAGE = "A minimalist blue LinkedIn banner for a launch."


def png(color):
    stream = BytesIO()
    Image.new("RGB", (80, 48), color).save(stream, format="PNG")
    return stream.getvalue()


def test_chat_replay_persists_one_turn_and_private_result(signed_in):
    request = {"session_id": "workflow", "message": MESSAGE}
    headers = {"Idempotency-Key": "chat-workflow-1"}

    def submit(_):
        return signed_in.post("/api/v1/chat", json=request, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, duplicate = pool.map(submit, range(2))
    assert first.status_code == duplicate.status_code == 200
    assets = first.json()["generated_image_urls"]
    assert len(assets) == 2 and duplicate.json()["generated_image_urls"] == assets
    history = signed_in.get("/api/v1/conversations/workflow").json()
    assert history["revision"] == len(history["messages"]) == 1
    assert history["messages"][0]["output"]["generated_image_urls"] == assets
    assert history["messages"][0]["output"]["mock"] is True
    assert (
        signed_in.post(
            "/api/v1/chat", json={**request, "message": "Another design"}, headers=headers
        ).status_code
        == 409
    )
    with database() as db:
        assert db.execute("SELECT COUNT(*) AS total FROM design_assets").fetchone()["total"] == 2


def test_queue_capacity_failure_rolls_back_chat_and_review(signed_in, monkeypatch):
    from src.api import generation

    monkeypatch.setattr(generation, "inline_mode", lambda: False)
    monkeypatch.setattr(generation, "redis_client", lambda: object())
    monkeypatch.setattr(job_store, "USER_LIMIT", 0)

    chat = {"session_id": "admission", "message": MESSAGE}
    review = {"file": ("review.png", png("white"), "image/png")}
    headers = {"Idempotency-Key": "admission-1"}
    assert signed_in.post("/api/v1/chat", json=chat, headers=headers).status_code == 429
    assert signed_in.post("/api/v1/design/review", files=review, headers=headers).status_code == 429
    assert signed_in.get("/api/v1/conversations/admission").json()["messages"] == []
    assert signed_in.get("/api/v1/assets").json() == []
    with database() as db:
        assert db.execute("SELECT COUNT(*) AS total FROM workflow_replays").fetchone()["total"] == 0

    monkeypatch.setattr(job_store, "USER_LIMIT", 2)
    admitted = signed_in.post("/api/v1/chat", json=chat, headers=headers)
    repeated = signed_in.post("/api/v1/chat", json=chat, headers=headers)
    assert admitted.status_code == repeated.status_code == 202
    identifier = admitted.json()["job"]["id"]
    assert repeated.json()["job"]["id"] == identifier
    assert signed_in.get("/api/v1/conversations/admission").json()["messages"][0]["job_id"] == identifier


def test_review_replay_uses_file_contents_and_respects_owner(signed_in, application, monkeypatch):
    monkeypatch.setenv("AI_VISION_MODE", "mock")
    headers = {"Idempotency-Key": "stable-upload-review"}
    path = "/api/v1/design/review"
    first = signed_in.post(path, files={"file": ("review.png", png("white"), "image/png")}, headers=headers)
    replay = signed_in.post(path, files={"file": ("renamed.png", png("white"), "image/png")}, headers=headers)
    assert first.status_code == replay.status_code == 200
    assert replay.json() == first.json()
    different = signed_in.post(path, files={"file": ("review.png", png("red"), "image/png")}, headers=headers)
    assert different.status_code == 409
    asset = first.json()["design_id"]
    other = make_client(application, "reviewer@example.com")
    assert other.post("/api/v1/design/review-asset", json={"asset_id": asset}).status_code == 404


def test_cursor_assets_and_archive_keep_existing_private_references(signed_in, application):
    assets = [
        signed_in.post(
            "/api/v1/assets", files={"file": (f"sample {color}.png", png(color), "image/png")}
        ).json()["asset_id"]
        for color in ("black", "red", "green")
    ]
    first = signed_in.get("/api/v1/asset-library?limit=2&kind=image&sort=oldest&search=sample").json()
    second = signed_in.get(
        "/api/v1/asset-library", params={"limit": 2, "sort": "oldest", "after": first["next_cursor"]}
    ).json()
    assert {item["id"] for item in first["items"] + second["items"]} == set(assets)
    assert len(first["items"]) == 2 and len(second["items"]) == 1 and second["next_cursor"] is None
    assert first["items"][0]["width"] == 80
    identifier = assets[0]
    other = make_client(application, "assets@example.com")
    assert other.get("/api/v1/asset-library", params={"after": identifier}).status_code == 404
    assert other.patch(f"/api/v1/asset-library/{identifier}", json={"archived": True}).status_code == 404
    assert signed_in.patch(f"/api/v1/asset-library/{identifier}", json={"archived": True}).status_code == 204
    assert [item["id"] for item in signed_in.get("/api/v1/asset-library?archived=true").json()["items"]] == [
        identifier
    ]
    assert signed_in.get(f"/api/v1/assets/{identifier}").status_code == 200
    assert other.get(f"/api/v1/assets/{identifier}").status_code == 404
    assert signed_in.patch(f"/api/v1/asset-library/{identifier}", json={"archived": False}).status_code == 204
    assert len(signed_in.get("/api/v1/asset-library").json()["items"]) == 3


def test_failed_and_retried_attempts_record_provider_usage(signed_in, monkeypatch):
    submitted = signed_in.post("/api/v1/jobs", json={"kind": "generate", "payload": {"subject": "Poster"}})
    identifier = submitted.json()["job"]["id"]

    def execute(*_):
        usage.record("generate", "test", "test", {}, 0.01, "failure")
        raise ApiError(503, "PROVIDER_BUSY", "Try again later.", retryable=True)

    monkeypatch.setattr(operations, "execute_operation", execute)
    run_job(identifier)
    assert signed_in.get(f"/api/v1/jobs/{identifier}").json()["state"] == "RETRYING"
    with database(write=True) as db:
        db.execute("UPDATE generation_jobs SET available_at = '2000' WHERE id = ?", (identifier,))
    run_job(identifier)
    with database() as db:
        outcomes = db.execute(
            "SELECT outcome FROM ai_usage_records WHERE job_id = ?", (identifier,)
        ).fetchall()
    assert [row["outcome"] for row in outcomes] == ["failure", "failure"]
