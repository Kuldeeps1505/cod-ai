import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def application(monkeypatch, tmp_path):
    monkeypatch.setenv("CODAI_ENV", "test")
    monkeypatch.setenv("CODAI_PROJECT_DB", str(tmp_path / "database.db"))
    monkeypatch.setenv("CODAI_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CODAI_ASSET_DIR", str(tmp_path / "assets"))
    monkeypatch.setenv("RATE_LIMIT_REGISTRATION", "500")
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "500")
    monkeypatch.setenv("RATE_LIMIT_GENERAL", "1000")
    monkeypatch.setenv("RATE_LIMIT_GENERATION", "500")
    monkeypatch.setenv("RATE_LIMIT_REVIEW", "500")
    monkeypatch.setenv("RATE_LIMIT_FEEDBACK", "500")
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setenv("AI_IMAGE_MODE", "mock")
    monkeypatch.setenv("JOB_EXECUTION", "inline")

    from main import create_app
    from src.config import settings
    from src.database import migrate
    from src.limits import redis_client

    settings.cache_clear()
    redis_client.cache_clear()
    migrate()
    yield create_app()
    settings.cache_clear()
    redis_client.cache_clear()


def make_client(application, email=None):
    client = TestClient(application, headers={"X-CoD-Request": "1"})
    if email:
        password = "password for tests"
        result = client.post(
            "/api/auth/register",
            json={
                "email": email,
                "password": password,
                "display_name": "Test User",
            },
        )
        assert result.status_code == 201, result.text
        assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200
    return client


@pytest.fixture
def browser(application):
    return make_client(application)


@pytest.fixture
def signed_in(application):
    return make_client(application, "owner@example.com")
