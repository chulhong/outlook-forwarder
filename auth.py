"""
Authentication manager for Gmail API.
Handles Google OAuth 2.0 flow, reads credentials.json, generates/refreshes token.json.
Supports automatic token refresh for long-running processes.
"""

from pathlib import Path
from typing import Any, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

# Scopes: Gmail insert/modify + Drive for oversized EML attachments
SCOPES = [
    "https://www.googleapis.com/auth/gmail.insert",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/drive.file",  # upload attachments for messages > 25MB
]

CREDENTIALS_FILE = Path("credentials.json")
TOKEN_FILE = Path("token.json")


def get_credentials(
    credentials_path: Optional[Path] = None,
    token_path: Optional[Path] = None,
) -> Credentials:
    """
    Obtain valid user credentials for Gmail API.
    Uses credentials.json and persists/refreshes token via token.json.
    Automatically refreshes expired tokens when refresh_token is present.
    """
    creds_path = credentials_path or CREDENTIALS_FILE
    tok_path = token_path or TOKEN_FILE

    if not creds_path.exists():
        raise FileNotFoundError(
            f"Credentials file not found: {creds_path}. "
            "Download it from Google Cloud Console (Gmail API enabled, OAuth 2.0 Desktop client)."
        )

    creds: Optional[Credentials] = None
    if tok_path.exists():
        creds = Credentials.from_authorized_user_file(str(tok_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
            creds = flow.run_local_server(port=0)

        with open(tok_path, "w") as f:
            f.write(creds.to_json())

    return creds
