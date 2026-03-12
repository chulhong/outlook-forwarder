"""
Google Drive API helpers for oversized EML migration.
Creates a migration folder and uploads attachments, returning shareable links.
"""

import re
import time
from typing import Any, List, Tuple

from googleapiclient.discovery import Resource
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload

from io import BytesIO

MIGRATION_FOLDER_NAME = "EML Migration Attachments"

# Reuse same backoff as gmail_api
MAX_RETRIES = 7
INITIAL_DELAY = 1
MAX_DELAY = 64


def _with_backoff(fn):
    def wrapped(*args, **kwargs):
        delay = INITIAL_DELAY
        last_error = None
        for attempt in range(MAX_RETRIES):
            try:
                return fn(*args, **kwargs)
            except HttpError as e:
                last_error = e
                if e.resp.status not in (403, 429):
                    raise
                if attempt == MAX_RETRIES - 1:
                    raise
                time.sleep(delay)
                delay = min(delay * 2, MAX_DELAY)
        raise last_error

    return wrapped


def _sanitize_filename(name: str) -> str:
    """Replace characters that are invalid in Drive file names."""
    if not name or not name.strip():
        return "attachment"
    # Remove path separators and other problematic chars
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name.strip())
    return name[:200] if len(name) > 200 else name or "attachment"


@_with_backoff
def _drive_files_list(service: Resource, q: str) -> List[dict]:
    result = service.files().list(q=q, spaces="drive", fields="files(id, name)").execute()
    return result.get("files", [])


@_with_backoff
def _drive_files_create(service: Resource, body: dict, media_body) -> dict:
    return service.files().create(body=body, media_body=media_body, fields="id, webViewLink").execute()


def get_or_create_migration_folder(service: Resource) -> str:
    """
    Return the Drive folder ID for 'EML Migration Attachments'.
    Creates it in the user's Drive root if it does not exist.
    """
    q = "mimeType='application/vnd.google-apps.folder' and name='{}' and trashed=false".format(
        MIGRATION_FOLDER_NAME.replace("'", "\\'")
    )
    files = _drive_files_list(service, q)
    if files:
        return files[0]["id"]
    # Create folder
    return _create_migration_folder(service)


@_with_backoff
def _create_migration_folder(service: Resource) -> str:
    body = {"name": MIGRATION_FOLDER_NAME, "mimeType": "application/vnd.google-apps.folder"}
    result = service.files().create(body=body, fields="id").execute()
    return result["id"]


def upload_attachment(
    service: Resource,
    folder_id: str,
    data: bytes,
    filename: str,
    mime_type: str = "application/octet-stream",
) -> Tuple[str, str]:
    """
    Upload an attachment to the given Drive folder.
    Returns (file_id, web_view_link). Link is for the same user (owner).
    """
    safe_name = _sanitize_filename(filename)
    body: dict[str, Any] = {
        "name": safe_name,
        "parents": [folder_id],
    }
    if mime_type and mime_type != "application/octet-stream":
        body["mimeType"] = mime_type
    media = MediaIoBaseUpload(BytesIO(data), mimetype=mime_type, resumable=True)
    result = _drive_files_create(service, body, media)
    file_id = result["id"]
    link = result.get("webViewLink") or "https://drive.google.com/file/d/{}/view".format(file_id)
    return (file_id, link)
