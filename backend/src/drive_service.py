import os
import json
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ['https://www.googleapis.com/auth/drive.file']
TOKEN_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'drive_token.json')

def _get_client_config() -> dict:
    """Build OAuth client config from environment variables."""
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/api/drive/oauth-callback")

    if not client_id or not client_secret:
        raise ValueError(
            "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be set in your .env file. "
            "Get them from https://console.cloud.google.com/"
        )

    return {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uris": [redirect_uri, "urn:ietf:wg:oauth:2.0:oob"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }

def get_credentials() -> Credentials | None:
    """Load existing token from disk, refresh if expired. Returns None if not authorized."""
    if not os.path.exists(TOKEN_PATH):
        return None

    creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save_token(creds)
        except Exception:
            return None

    return creds if creds and creds.valid else None

def _save_token(creds: Credentials):
    os.makedirs(os.path.dirname(TOKEN_PATH), exist_ok=True)
    with open(TOKEN_PATH, "w") as f:
        f.write(creds.to_json())

def get_auth_url() -> str:
    """Generate the Google OAuth authorization URL for the user to visit."""
    config = _get_client_config()
    flow = InstalledAppFlow.from_client_config(config, SCOPES)
    flow.redirect_uri = config["installed"]["redirect_uris"][0]
    auth_url, _ = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent'
    )
    return auth_url

def exchange_code_for_token(code: str) -> Credentials:
    """Exchange a Google OAuth authorization code for credentials and save them."""
    config = _get_client_config()
    flow = InstalledAppFlow.from_client_config(config, SCOPES)
    flow.redirect_uri = config["installed"]["redirect_uris"][0]
    flow.fetch_token(code=code)
    creds = flow.credentials
    _save_token(creds)
    return creds

def upload_to_google_drive(file_path: str) -> dict:
    """
    Upload a file to the authenticated user's Google Drive.
    Returns {'success': True, 'file_id': ..., 'web_view_link': ...}
    """
    creds = get_credentials()
    if not creds:
        raise PermissionError("Not authorized. Please connect Google Drive first via /api/drive/auth-url.")

    service = build('drive', 'v3', credentials=creds)
    file_name = os.path.basename(file_path)

    file_metadata = {'name': file_name}
    media = MediaFileUpload(file_path, resumable=True)

    uploaded = service.files().create(
        body=file_metadata,
        media_body=media,
        fields='id, webViewLink'
    ).execute()

    return {
        "success": True,
        "file_id": uploaded.get("id"),
        "web_view_link": uploaded.get("webViewLink"),
        "file_name": file_name,
    }

def is_authorized() -> bool:
    """Check if a valid Drive token exists on disk."""
    return get_credentials() is not None
