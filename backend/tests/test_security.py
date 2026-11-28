from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import make_client
from cryptography.fernet import Fernet
from test_project_store import png_bytes

from src import brand_scraper, drive_service, project_store
from src.database import database
from src.identity import COOKIE, digest

PROJECT = {"title": "Product launch", "category": "branding", "brief": {}}


def test_account_sessions_expire_and_revoke(signed_in, browser):
    value = signed_in.cookies[COOKIE]
    assert signed_in.get("/api/users/me").status_code == 200
    with database() as db:
        row = db.execute("SELECT token_hash FROM user_sessions").fetchone()
        assert row["token_hash"] == digest(value)
        assert (
            db.execute("SELECT password_hash FROM users").fetchone()["password_hash"].startswith("$argon2id$")
        )
        db.execute("UPDATE user_sessions SET expires_at = '2000-01-01T00:00:00+00:00'")
    assert signed_in.get("/api/users/me").status_code == 401
    assert (
        signed_in.post(
            "/api/auth/login", json={"email": "owner@example.com", "password": "password for tests"}
        ).status_code
        == 200
    )
    current = signed_in.cookies[COOKIE]
    assert current != value
    assert signed_in.post("/api/auth/logout").status_code == 204
    browser.cookies.set(COOKIE, current)
    assert browser.get("/api/users/me").status_code == 401


def test_csrf_and_cors(signed_in):
    result = signed_in.post("/api/projects", json=PROJECT, headers={"Origin": "https://untrusted.example"})
    assert result.status_code == 403
    assert result.headers.get("access-control-allow-origin") is None
    assert result.json()["error"]["request_id"] == result.headers["x-request-id"]
    assert signed_in.post("/api/projects", json=PROJECT, headers={"X-CoD-Request": ""}).status_code == 403
    allowed = signed_in.post("/api/projects", json=PROJECT, headers={"Origin": "http://localhost:3000"})
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_workspace_roles_and_cross_workspace_project_access(application, signed_in):
    collaborator = make_client(application, "viewer@example.com")
    first = signed_in.post("/api/workspaces", json={"name": "Studio A"}).json()
    other = collaborator.post("/api/workspaces", json={"name": "Studio B"}).json()
    project = signed_in.post("/api/projects", json={**PROJECT, "workspace_id": first["id"]}).json()
    href = f"/api/projects/{project['id']}"
    assert collaborator.get(href).status_code == 404
    assert (
        collaborator.post("/api/projects", json={**PROJECT, "workspace_id": first["id"]}).status_code == 404
    )
    assert signed_in.post("/api/projects", json={**PROJECT, "workspace_id": other["id"]}).status_code == 404
    assert (
        signed_in.put(
            f"/api/workspaces/{first['id']}/members", json={"email": "viewer@example.com", "role": "viewer"}
        ).status_code
        == 200
    )
    assert collaborator.get(href).status_code == 200
    assert collaborator.put(href, json=PROJECT).status_code == 404
    assert collaborator.delete(href).status_code == 404
    assert collaborator.get("/api/projects").json()["items"][0]["id"] == project["id"]
    assert (
        signed_in.put(
            f"/api/workspaces/{first['id']}/members", json={"email": "viewer@example.com", "role": "editor"}
        ).status_code
        == 200
    )
    assert collaborator.put(href, json=PROJECT).status_code == 200


def test_legacy_claim_once(application, signed_in, browser):
    legacy = project_store.create_project("Legacy project", "branding", {})
    path = f"/api/projects/{legacy['id']}"
    assert browser.get(path, headers={"X-Project-Token": legacy["access_token"]}).status_code == 401
    assert signed_in.get(path).status_code == 404
    assert signed_in.post(path + "/claim", json={"token": "x" * 32}).status_code == 404
    assert signed_in.post(path + "/claim", json={"token": legacy["access_token"]}).status_code == 200
    other = make_client(application, "other@example.com")
    assert other.post(path + "/claim", json={"token": legacy["access_token"]}).status_code == 404
    assert signed_in.get(path).status_code == 200


def test_private_generation_and_asset_processing(application, signed_in, browser):
    response = signed_in.post(
        "/api/chat",
        json={
            "session_id": "design1",
            "message": "A minimalist blue LinkedIn banner for the launch",
        },
    )
    assert response.status_code == 200, response.text
    asset = response.json()["generated_image_url"]
    assert browser.get(f"/api/assets/{asset}").status_code == 401
    assert browser.get(f"/outputs/{asset}").status_code == 404
    other = make_client(application, "stranger@example.com")
    assert other.get(f"/api/assets/{asset}").status_code == 404
    assert (
        other.post("/api/action/text-overlay", json={"asset_id": asset, "heading": "launch"}).status_code
        == 404
    )
    assert (
        signed_in.post(
            "/api/action/text-overlay", json={"asset_id": "invalid", "heading": "launch"}
        ).status_code
        == 422
    )
    response = signed_in.post("/api/action/text-overlay", json={"asset_id": asset, "heading": "Launch"})
    assert response.status_code == 200, response.text
    assert (
        signed_in.get(f"/api/assets/{response.json()['new_image_path']}").headers["cache-control"]
        == "private, no-store"
    )


def test_review_scope_and_expiry(signed_in, browser):
    project = signed_in.post("/api/projects", json=PROJECT).json()
    other = signed_in.post("/api/projects", json=PROJECT).json()
    path = f"/api/projects/{project['id']}"
    unrelated = f"/api/projects/{other['id']}"
    version = signed_in.post(path + "/versions", files={"file": ("one.png", png_bytes(), "image/png")}).json()
    assert signed_in.post(unrelated + "/review-links", json={"version_id": version["id"]}).status_code == 404
    link = signed_in.post(path + "/review-links", json={"version_id": version["id"]}).json()
    assert browser.get("/api/reviews/" + link["url_path"].split("/")[-1] + "/image").status_code == 200
    assert browser.get(path + "/versions/" + version["id"] + "/image").status_code == 401
    with database() as db:
        db.execute("UPDATE review_links SET expires_at = '2000-01-01T00:00:00+00:00'")
    assert browser.get("/api/reviews/" + link["url_path"].split("/")[-1]).status_code == 404


def test_concurrent_project_versions_are_unique(application):
    project = project_store.create_project("Test", "branding", {})

    def create(index):
        return project_store.add_version(
            project["id"], project["access_token"], png_bytes(), "image.png", str(index), ""
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        versions = list(pool.map(create, range(12)))
    assert sorted(version["version_number"] for version in versions) == list(range(1, 13))


def test_local_rate_limit_retry_information(signed_in, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "1")
    payload = {"email": "attempt-limit@example.com", "password": "incorrect"}
    first = signed_in.post("/api/auth/login", json=payload)
    assert first.status_code in {401, 429}
    response = signed_in.post("/api/auth/login", json=payload)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    assert response.json()["error"]["retryable"] is True


def test_scraper_rejects_private_resolution_before_connect(monkeypatch):
    def resolve(*args, **kwargs):
        return [(None, None, None, None, ("10.5.0.1", 443))]

    monkeypatch.setattr(brand_scraper.socket, "getaddrinfo", resolve)
    with pytest.raises(ValueError, match="public"):
        brand_scraper._destination("https://brand.example")
    assert brand_scraper.scrape_brand_context("https://brand.example") is None


def test_drive_state_is_session_bound_and_single_use(application, signed_in, monkeypatch):
    other = make_client(application, "drive-other@example.com")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://localhost:3000/api/v1/drive/oauth-callback")
    monkeypatch.setenv("DRIVE_ENCRYPTION_KEYS", Fernet.generate_key().decode())
    monkeypatch.setattr(
        drive_service,
        "_fetch_tokens",
        lambda *args: drive_service.GoogleTokens(
            access_token="fake-access", refresh_token="fake-refresh", expires_at="3000-01-01T00:00:00"
        ),
    )
    start_url = signed_in.post("/api/drive/auth-url").json()["auth_url"]
    state = parse_qs(urlsplit(start_url).query)["state"][0]
    callback = "/api/drive/oauth-callback"
    assert (
        other.get(callback, params={"state": state, "code": "code"}, follow_redirects=False).status_code
        == 400
    )
    assert (
        signed_in.get(callback, params={"state": state, "code": "code"}, follow_redirects=False).status_code
        == 307
    )
    assert (
        signed_in.get(callback, params={"state": state, "code": "code"}, follow_redirects=False).status_code
        == 400
    )
    assert signed_in.get("/api/drive/status").json() == {"authorized": True}
    assert other.get("/api/drive/status").json() == {"authorized": False}
    with database() as db:
        assert (
            "fake-access"
            not in db.execute("SELECT ciphertext FROM oauth_credentials").fetchone()["ciphertext"]
        )
    monkeypatch.setattr(drive_service.httpx, "post", lambda *args, **kwargs: SimpleNamespace(status_code=200))
    assert signed_in.delete("/api/drive").status_code == 204
    assert signed_in.get("/api/drive/status").json() == {"authorized": False}
