import os
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest
from conftest import make_client
from fastapi.testclient import TestClient
from psycopg.sql import SQL, Identifier
from test_project_store import png_bytes

from src.database import database, migrate, pool_stats

pytestmark = pytest.mark.integration


@pytest.fixture
def stack(monkeypatch, tmp_path):
    db_url = os.getenv("CODAI_TEST_DATABASE_URL")
    redis_url = os.getenv("CODAI_TEST_REDIS_URL")
    if not db_url or not redis_url:
        pytest.skip("Set CODAI_TEST_DATABASE_URL and CODAI_TEST_REDIS_URL for integration tests.")
    schema = "it_" + uuid.uuid4().hex[:20]
    with psycopg.connect(db_url) as admin:
        admin.execute(SQL("CREATE SCHEMA {}").format(Identifier(schema)))
    # The fixture uses a URI because runtime configuration requires URI inputs.
    import urllib.parse

    parsed = urllib.parse.urlsplit(db_url)
    options = urllib.parse.urlencode({"options": f"-csearch_path={schema}"})
    monkeypatch.setenv(
        "DATABASE_URL",
        urllib.parse.urlunsplit(
            parsed._replace(
                query="&".join(filter(None, (parsed.query, options))),
            )
        ),
    )
    monkeypatch.setenv("REDIS_URL", redis_url)
    monkeypatch.delenv("CODAI_PROJECT_DB", raising=False)
    monkeypatch.setenv("CODAI_ENV", "test")
    monkeypatch.setenv("AI_IMAGE_MODE", "mock")
    monkeypatch.setenv("AI_VISION_MODE", "mock")
    monkeypatch.setenv("RATE_LIMIT_REGISTRATION", "500")
    monkeypatch.setenv("RATE_LIMIT_GENERAL", "1000")
    monkeypatch.setenv("CODAI_ASSET_DIR", str(tmp_path / "assets"))
    monkeypatch.setenv("CODAI_UPLOAD_DIR", str(tmp_path / "versions"))
    monkeypatch.setenv("JOB_EXECUTION", "worker")
    monkeypatch.setenv("DB_POOL_MIN_SIZE", "1")
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "5")
    monkeypatch.delenv("HF_TOKEN", raising=False)
    if endpoint := os.environ.get("CODAI_TEST_S3_ENDPOINT"):
        monkeypatch.setenv("ASSET_S3_ENDPOINT", endpoint)
        monkeypatch.setenv("ASSET_S3_BUCKET", schema.replace("_", "-"))
    else:
        monkeypatch.delenv("ASSET_S3_BUCKET", raising=False)

    from bootstrap import initialize_storage
    from main import create_app
    from src.config import settings
    from src.limits import redis_client
    from src.object_storage import s3_client

    settings.cache_clear()
    redis_client.cache_clear()
    s3_client.cache_clear()
    assert migrate()
    assert not migrate()
    initialize_storage()

    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[2])
    subprocesses = []

    def start_worker(queue, *args):
        logfile = (tmp_path / f"{queue.replace(',', '-')}.log").open("a")
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "src.worker:app",
                "worker",
                "-Q",
                queue,
                "--concurrency=1",
                "--loglevel=WARNING",
                "--hostname",
                f"{uuid.uuid4().hex[:10]}@%h",
                *args,
            ],
            env=environment,
            stdout=logfile,
            stderr=subprocess.STDOUT,
        )
        logfile.close()
        subprocesses.append(process)
        return process

    try:
        yield create_app(), start_worker
    finally:
        for process in subprocesses:
            if process.poll() is None:
                process.terminate()
        for process in subprocesses:
            try:
                process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        settings.cache_clear()
        redis_client.cache_clear()
        s3_client.cache_clear()
        with psycopg.connect(db_url) as admin:
            admin.execute(SQL("DROP SCHEMA {} CASCADE").format(Identifier(schema)))


def test_real_postgres_pool_and_concurrent_versions(stack):
    application, _ = stack
    assert application
    with TestClient(application):
        client = make_client(application, f"owner-{uuid.uuid4().hex[:8]}@example.com")
        response = client.post("/api/v1/projects", json={"title": "Release", "category": "branding"})
        assert response.status_code == 200, response.text
        project_id = response.json()["id"]

        def add(index):
            return client.post(
                f"/api/v1/projects/{project_id}/versions",
                files={"file": ("design.png", png_bytes(), "image/png")},
                data={"label": str(index)},
            )

        with ThreadPoolExecutor(max_workers=7) as pool:
            results = list(pool.map(add, range(10)))
        assert all(entry.status_code == 200 for entry in results), [entry.text for entry in results]
        assert sorted(entry.json()["version_number"] for entry in results) == list(range(1, 11))
        with database() as db:
            plan = db.execute(
                "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT id FROM project_versions WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            assert plan["QUERY PLAN"][0]["Execution Time"] >= 0
        assert pool_stats()["requests_num"] >= 10


def test_distributed_job_reaches_worker_and_private_storage(stack, tmp_path):
    application, start_worker = stack
    start_worker("maintenance", "--beat", f"--schedule={tmp_path / 'beat-schedule'}")
    start_worker("generation")
    client = make_client(application, f"worker-{uuid.uuid4().hex[:8]}@example.com")
    response = client.post(
        "/api/v1/jobs",
        json={"kind": "generate", "payload": {"subject": "Testing a job"}},
        headers={"Idempotency-Key": "distribution-test"},
    )
    assert response.status_code == 202, response.text
    job = response.json()["job"]["id"]
    for _ in range(45):
        check = client.get(f"/api/v1/jobs/{job}").json()
        if check.get("state") in {"COMPLETED", "FAILED"}:
            break
        time.sleep(1)
    assert check["state"] == "COMPLETED", check
    result = client.get(f"/api/v1/jobs/{job}/result").json()
    other_api_instance = TestClient(application)
    other_api_instance.cookies.update(client.cookies)
    assert other_api_instance.get(f"/api/v1/assets/{result['generated_image_url']}").content.startswith(
        b"\x89PNG"
    )
    anonymous = TestClient(application)
    assert anonymous.get(f"/api/v1/assets/{result['generated_image_url']}").status_code == 401


def test_terminated_lease_holder_recovers_through_celery(stack, tmp_path):
    application, start_worker = stack
    client = make_client(application, f"resume-{uuid.uuid4().hex[:8]}@example.com")
    response = client.post(
        "/api/v1/jobs", json={"kind": "generate", "payload": {"subject": "Recover a poster"}}
    )
    assert response.status_code == 202
    job = response.json()["job"]["id"]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2])
    lease_holder = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "from src.job_store import begin; import signal, sys; assert begin(sys.argv[1]); signal.pause()",
            job,
        ],
        env=env,
    )
    try:
        for _ in range(40):
            if client.get(f"/api/v1/jobs/{job}").json().get("state") == "PROCESSING":
                break
            time.sleep(0.1)
        assert client.get(f"/api/v1/jobs/{job}").json()["state"] == "PROCESSING"
    finally:
        lease_holder.terminate()
        lease_holder.wait(timeout=5)
    # Advance the lease deadline rather than waiting the deployment's twelve minutes.
    with database() as db:
        db.execute("UPDATE generation_jobs SET lease_until = '2000' WHERE id = ?", (job,))
    start_worker("maintenance", "--beat", f"--schedule={tmp_path / 'recovery-beat'}")
    start_worker("generation")
    for _ in range(40):
        state = client.get(f"/api/v1/jobs/{job}").json()
        if state.get("state") in {"COMPLETED", "FAILED"}:
            break
        time.sleep(1)
    assert state["state"] == "COMPLETED" and state["attempt"] == 2, state
    with database() as db:
        attempts = db.execute(
            "SELECT error_code FROM job_attempts WHERE job_id = ? ORDER BY attempt", (job,)
        ).fetchall()
        assert [item["error_code"] for item in attempts] == ["WORKER_INTERRUPTED", None]


def test_required_dependency_readiness_failure(stack, monkeypatch):
    from src.config import settings
    from src.limits import redis_client

    application, _ = stack
    client = TestClient(application)
    assert client.get("/health/ready").status_code == 200
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    settings.cache_clear()
    redis_client.cache_clear()
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 503
    assert client.get("/api/v1/projects").json()["error"]["code"] == "RATE_LIMITER_UNAVAILABLE"
    monkeypatch.setenv("DATABASE_URL", "postgresql://codai@127.0.0.1:1/codai")
    assert client.get("/health/ready").json()["error"]["code"] == "DEPENDENCY_UNAVAILABLE"


def test_chat_replay_dispatches_on_commit_without_scheduler(stack):
    application, start_worker = stack
    start_worker("generation")
    client = make_client(application, f"chat-{uuid.uuid4().hex[:8]}@example.com")
    body = {"session_id": "durable", "message": "A minimalist blue LinkedIn banner for the launch."}
    headers = {"Idempotency-Key": "durable-turn"}

    def submit(_):
        return client.post("/api/v1/chat", json=body, headers=headers)

    with ThreadPoolExecutor(max_workers=3) as pool:
        requests = list(pool.map(submit, range(3)))
    assert all(response.status_code == 202 for response in requests), [response.text for response in requests]
    job_ids = {response.json()["job"]["id"] for response in requests}
    assert len(job_ids) == 1
    (job,) = job_ids
    history = client.get("/api/v1/conversations/durable").json()
    assert history["revision"] == 1 and history["messages"][0]["job_id"] == job
    for _ in range(40):
        state = client.get(f"/api/v1/jobs/{job}").json()
        if state.get("state") in {"COMPLETED", "FAILED"}:
            break
        time.sleep(0.25)
    assert state["state"] == "COMPLETED", state
    assert client.get(f"/api/v1/jobs/{job}/result").json()["mock"] is True
    assert [item["id"] for item in client.get("/api/v1/jobs?state=COMPLETED").json()["items"]] == [job]
    with database() as db:
        assert db.execute("SELECT COUNT(*) AS total FROM job_attempts").fetchone()["total"] == 1


def test_postgres_asset_catalog_search_and_cursor(stack):
    application, _ = stack
    client = make_client(application, f"catalog-{uuid.uuid4().hex[:8]}@example.com")
    for index in range(2):
        uploaded = client.post(
            "/api/v1/assets",
            files={"file": (f"cover {index}.png", png_bytes(), "image/png")},
        )
        assert uploaded.status_code == 201, uploaded.text
    first = client.get("/api/v1/asset-library", params={"kind": "image", "search": "cover", "limit": 1})
    assert first.status_code == 200, first.text
    page = first.json()
    assert len(page["items"]) == 1 and page["next_cursor"] == page["items"][0]["id"]
    second = client.get(
        "/api/v1/asset-library",
        params={"kind": "image", "search": "cover", "limit": 1, "after": page["next_cursor"]},
    )
    assert second.status_code == 200, second.text
    assert second.json()["items"][0]["id"] != page["items"][0]["id"]
    assert second.json()["next_cursor"] is None
