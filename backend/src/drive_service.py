import base64
import hashlib
import os
import secrets
from pathlib import Path

import httpx
from cryptography.fernet import Fernet, MultiFernet
from pydantic import BaseModel, ValidationError

from .config import settings
from .database import database
from .errors import ApiError
from .identity import Principal, audit, digest, expires, now

_SCOPE = "https://www.googleapis.com/auth/drive.file"
_OAUTH_ENDPOINT = "https://oauth2.googleapis.com/token"
_PROVIDER = "google_drive"


class GoogleTokens(BaseModel):
    access_token: str
    refresh_token: str
    expires_at: str


def _configuration() -> tuple[str, str, str]:
    client, secret, redirect = (
        os.getenv(name) for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI")
    )
    if (
        not client
        or not secret
        or not redirect
        or (settings().secure and not redirect.startswith("https://"))
    ):
        raise ApiError(503, "DRIVE_UNAVAILABLE", "Google Drive is unavailable.")
    return client, secret, redirect


def _encryption() -> MultiFernet:
    try:
        keys = os.environ["DRIVE_ENCRYPTION_KEYS"].split(",")
        return MultiFernet([Fernet(key.strip().encode()) for key in keys])
    except (KeyError, ValueError) as exc:
        raise ApiError(503, "DRIVE_UNAVAILABLE", "Google Drive is unavailable.") from exc


def get_auth_url(user: Principal) -> str:
    client, _, redirect = _configuration()
    _encryption()
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    with database(write=True) as db:
        db.execute(
            "DELETE FROM oauth_states WHERE expires_at <= ? OR session_hash = ?", (now(), user.session_hash)
        )
        db.execute(
            "INSERT INTO oauth_states VALUES (?, ?, ?, ?, ?)",
            (digest(state), user.id, user.session_hash, verifier, expires(minutes=10)),
        )
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = httpx.URL(
        "https://accounts.google.com/o/oauth2/v2/auth",
        params={
            "client_id": client,
            "redirect_uri": redirect,
            "response_type": "code",
            "state": state,
            "scope": _SCOPE,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent",
        },
    )
    return str(url)


def _fetch_tokens(data: dict[str, str], old_refresh: str = "") -> GoogleTokens:
    client, secret, _ = _configuration()
    try:
        response = httpx.post(
            _OAUTH_ENDPOINT, data={**data, "client_id": client, "client_secret": secret}, timeout=12
        )
        response.raise_for_status()
        payload = response.json()
        refresh = payload.get("refresh_token") or old_refresh
        if not refresh or (_SCOPE not in payload.get("scope", _SCOPE).split()):
            raise ValueError("Drive permission was not granted.")
        return GoogleTokens(
            access_token=payload["access_token"],
            refresh_token=refresh,
            expires_at=expires(minutes=max(0, int(payload["expires_in"]) // 60 - 2)),
        )
    except (httpx.HTTPError, KeyError, ValueError, TypeError, ValidationError) as exc:
        raise ApiError(502, "DRIVE_AUTHORIZATION_FAILED", "Google Drive authorization failed.") from exc


def finish_authorization(user: Principal, state: str, code: str) -> None:
    _, _, redirect = _configuration()
    encryption = _encryption()
    with database(write=True) as db:
        record = db.execute(
            """DELETE FROM oauth_states WHERE state_hash = ? AND user_id = ? AND session_hash = ?
            AND expires_at > ? RETURNING verifier""",
            (digest(state), user.id, user.session_hash, now()),
        ).fetchone()
    if record is None:
        raise ApiError(400, "INVALID_OAUTH_STATE", "The authorization request has expired or is invalid.")
    credentials = _fetch_tokens(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect,
            "code_verifier": record["verifier"],
        }
    )
    with database(write=True) as db:
        active = db.locked(
            "SELECT 1 FROM user_sessions WHERE token_hash = ? AND expires_at > ?", (user.session_hash, now())
        ).fetchone()
        if not active:
            raise ApiError(401, "AUTHENTICATION_REQUIRED", "Sign in to continue.")
        db.execute(
            """INSERT INTO oauth_credentials VALUES (?, ?, ?) ON CONFLICT (user_id, provider)
            DO UPDATE SET ciphertext = excluded.ciphertext""",
            (user.id, _PROVIDER, encryption.encrypt(credentials.model_dump_json().encode()).decode()),
        )
        audit(db, user.id, "drive.connect")


def _ciphertext(user_id: str) -> str | None:
    with database() as db:
        row = db.execute(
            "SELECT ciphertext FROM oauth_credentials WHERE user_id = ? AND provider = ?",
            (user_id, _PROVIDER),
        ).fetchone()
    return row["ciphertext"] if row else None


def is_authorized(user_id: str) -> bool:
    return _ciphertext(user_id) is not None


def disconnect(user: Principal) -> None:
    ciphertext = _ciphertext(user.id)
    if not ciphertext:
        return
    credentials = GoogleTokens.model_validate_json(_encryption().decrypt(ciphertext.encode()))
    try:
        response = httpx.post(
            "https://oauth2.googleapis.com/revoke", data={"token": credentials.refresh_token}, timeout=10
        )
        if response.status_code != 200 and not (
            response.status_code == 400 and response.json().get("error") == "invalid_token"
        ):
            response.raise_for_status()
    except (httpx.HTTPError, ValueError) as exc:
        raise ApiError(
            502, "DRIVE_REVOCATION_FAILED", "Could not revoke Google Drive access.", retryable=True
        ) from exc
    with database(write=True) as db:
        db.execute(
            "DELETE FROM oauth_credentials WHERE user_id = ? AND provider = ? AND ciphertext = ?",
            (user.id, _PROVIDER, ciphertext),
        )
        audit(db, user.id, "drive.disconnect")


def upload_to_google_drive(user_id: str, path: Path, mime_type: str) -> dict:
    import json

    ciphertext = _ciphertext(user_id)
    if not ciphertext:
        raise ApiError(409, "DRIVE_NOT_CONNECTED", "Connect Google Drive first.")
    encryption = _encryption()
    tokens = GoogleTokens.model_validate_json(encryption.decrypt(ciphertext.encode()))
    if tokens.expires_at <= now():
        tokens = _fetch_tokens(
            {"grant_type": "refresh_token", "refresh_token": tokens.refresh_token}, tokens.refresh_token
        )
        with database(write=True) as db:
            update = db.execute(
                "UPDATE oauth_credentials SET ciphertext = ? WHERE user_id = ? AND provider = ? AND ciphertext = ?",
                (
                    encryption.encrypt(tokens.model_dump_json().encode()).decode(),
                    user_id,
                    _PROVIDER,
                    ciphertext,
                ),
            )
            if update.rowcount != 1:
                raise ApiError(409, "DRIVE_CONNECTION_CHANGED", "Google Drive connection changed. Try again.")
    boundary = secrets.token_hex(24)
    metadata = json.dumps({"name": "CoD AI design" + path.suffix}).encode()
    body = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
        + metadata
        + f"\r\n--{boundary}\r\nContent-Type: {mime_type}\r\n\r\n".encode()
        + path.read_bytes()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    try:
        response = httpx.post(
            "https://www.googleapis.com/upload/drive/v3/files",
            params={"uploadType": "multipart", "fields": "id,webViewLink"},
            headers={
                "Content-Type": f"multipart/related; boundary={boundary}",
                "Authorization": f"Bearer {tokens.access_token}",
            },
            content=body,
            timeout=25,
        )
        response.raise_for_status()
        result = response.json()
        drive_id = result["id"]
        return {"success": True, "file_id": drive_id, "web_view_link": result.get("webViewLink")}
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise ApiError(502, "DRIVE_UPLOAD_FAILED", "Google Drive could not upload this design.") from exc
