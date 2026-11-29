from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from conftest import make_client

from src import flux_client, job_store, operations, refinement_agent
from src.database import database
from src.design_review import VisualCriteria, VisualEvaluation
from src.errors import ApiError
from src.job_runner import run_job


def submit(client, kind="generate", payload=None, key=None):
    return client.post(
        "/api/v1/jobs",
        json={"kind": kind, "payload": payload or {"subject": "Poster"}},
        headers={"Idempotency-Key": key} if key else {},
    )


def test_idempotent_submission_and_duplicate_delivery(application, signed_in):
    first = submit(signed_in, key="test-first")
    assert first.status_code == 202
    job = first.json()["job"]
    assert submit(signed_in, key="test-first").json()["job"]["id"] == job["id"]
    assert submit(signed_in, payload={"subject": "Different"}, key="test-first").status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run_job, [job["id"], job["id"]]))
    result = signed_in.get(f"/api/v1/jobs/{job['id']}/result")
    assert result.status_code == 200
    assert len(result.json()["generated_image_urls"]) == 2
    with database() as db:
        assert db.execute("SELECT COUNT(*) AS count FROM job_attempts").fetchone()["count"] == 1
        assert (
            db.execute(
                "SELECT COUNT(*) AS count FROM design_assets WHERE job_id = ?", (job["id"],)
            ).fetchone()["count"]
            == 2
        )
    other = make_client(application, "job-other@example.com")
    assert other.get(f"/api/v1/jobs/{job['id']}").status_code == 404
    assert other.get(f"/api/v1/jobs/{job['id']}/events").status_code == 404
    stream = signed_in.get(f"/api/v1/jobs/{job['id']}/events")
    assert "event: job" in stream.text and "COMPLETED" in stream.text


def test_cancellation_distinguishes_queued_and_processing(signed_in):
    job = submit(signed_in).json()["job"]
    assert signed_in.post(f"/api/v1/jobs/{job['id']}/cancel").json()["state"] == "CANCELLED"
    assert job_store.begin(job["id"]) is None
    active = submit(signed_in).json()["job"]
    assert job_store.begin(active["id"])
    assert signed_in.post(f"/api/v1/jobs/{active['id']}/cancel").status_code == 409


def test_retry_backoff_and_permanent_error_metadata(signed_in, monkeypatch):
    identifier = submit(signed_in).json()["job"]["id"]

    def fail(*args):
        read_busy = ApiError(
            503, "PROVIDER_BUSY", "Please retry later.", retryable=True, headers={"Retry-After": "15"}
        )
        raise read_busy

    monkeypatch.setattr(operations, "execute_operation", fail)
    run_job(identifier)
    result = signed_in.get(f"/api/v1/jobs/{identifier}").json()
    assert result["state"] == "RETRYING" and result["error"]["retryable"]
    assert job_store.begin(identifier) is None
    with database() as db:
        db.execute("UPDATE generation_jobs SET available_at = '2000' WHERE id = ?", (identifier,))

    def permanent(*args):
        raise ApiError(422, "BAD_INPUT", "Invalid design details.")

    monkeypatch.setattr(operations, "execute_operation", permanent)
    run_job(identifier)
    result = signed_in.get(f"/api/v1/jobs/{identifier}").json()
    assert result["state"] == "FAILED" and result["attempt"] == 2
    assert result["error"]["code"] == "BAD_INPUT"
    assert signed_in.post(f"/api/v1/jobs/{identifier}/retry").json()["job"]["state"] == "PENDING"


def test_image_provider_payment_failure_explains_billing_and_stops_job(signed_in, monkeypatch):
    class PaymentRequired(Exception):
        response = SimpleNamespace(status_code=402)

    class Provider:
        def text_to_image(self, **kwargs):
            raise PaymentRequired("private provider response")

    monkeypatch.setenv("AI_IMAGE_MODE", "provider")
    monkeypatch.setenv("HF_TOKEN", "test-token")
    monkeypatch.setattr(flux_client, "InferenceClient", lambda **kwargs: Provider())
    identifier = submit(signed_in).json()["job"]["id"]

    run_job(identifier)

    job = signed_in.get(f"/api/v1/jobs/{identifier}").json()
    assert job["state"] == "FAILED" and job["attempt"] == 1
    assert job["error"]["code"] == "AI_PROVIDER_PAYMENT_REQUIRED"
    assert "Inference Providers credits and billing" in job["error"]["message"]
    assert "private provider response" not in job["error"]["message"]
    assert job["error"]["retryable"] is False
    assert signed_in.get(f"/api/v1/jobs/{identifier}/result").status_code == 409


def test_lease_expiration_prevents_old_attempt_from_publishing(signed_in):
    identifier = submit(signed_in).json()["job"]["id"]
    abandoned = job_store.begin(identifier)
    assert abandoned
    with database() as db:
        db.execute("UPDATE generation_jobs SET lease_until = '2000' WHERE id = ?", (identifier,))
    job_store.recover()
    with database(write=True) as db:
        assert not job_store.complete(db, abandoned, {"wrong": "output"})
        db.execute("UPDATE generation_jobs SET available_at = '2000' WHERE id = ?", (identifier,))
    run_job(identifier)
    final = signed_in.get(f"/api/v1/jobs/{identifier}").json()
    assert final["state"] == "COMPLETED"
    assert final["attempt"] == 2


def test_blob_upload_failure_keeps_result_unpublished(signed_in, monkeypatch, tmp_path):
    from src import object_storage

    real_put = object_storage.put
    uploads = []

    def fail_second(*args):
        uploads.append(args)
        if len(uploads) == 2:
            raise OSError("Simulated write error")
        real_put(*args)

    monkeypatch.setattr(object_storage, "put", fail_second)
    identifier = submit(signed_in).json()["job"]["id"]
    run_job(identifier)
    assert signed_in.get(f"/api/v1/jobs/{identifier}").json()["state"] == "FAILED"
    assert list((tmp_path / "assets").iterdir()) == []
    with database() as db:
        assert db.execute("SELECT COUNT(*) AS count FROM design_assets").fetchone()["count"] == 0


def test_refinement_compares_actual_images_and_keeps_best(signed_in, monkeypatch):
    scores = iter([4, 2, 3])
    evaluated = []

    def inspect_image(image: bytes, brief: str):
        assert image.startswith(b"\x89PNG\r\n")
        evaluated.append(image)
        score = next(scores)
        return VisualEvaluation(
            criteria=VisualCriteria(**dict.fromkeys(VisualCriteria.model_fields, score)),
            improvements="Move the heading.",
        )

    monkeypatch.setattr(refinement_agent, "evaluate_design_image", inspect_image)
    result = signed_in.post("/api/v1/agent/refine", json={"prompt": "A chart design", "iterations": 3}).json()
    assert len(evaluated) == 3
    assert result["best_image"] == result["iterations"][0]["image"]
    assert result["iterations"][0]["score"] == 4


def test_queue_admission_respects_global_and_account_caps(application, signed_in, monkeypatch):
    other = make_client(application, "capacity@example.com")
    monkeypatch.setattr(job_store, "USER_LIMIT", 1)
    monkeypatch.setattr(job_store, "QUEUE_LIMIT", 2)
    assert submit(signed_in, key="capacity-1").status_code == 202
    assert submit(signed_in, key="capacity-1").status_code == 202
    assert submit(signed_in, key="capacity-2").status_code == 429
    assert submit(other, key="capacity-1").status_code == 202
    third = make_client(application, "capacity-three@example.com")
    assert submit(third, key="capacity-1").json()["error"]["code"] == "QUEUE_FULL"
