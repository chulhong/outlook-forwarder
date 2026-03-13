"""
Gmail API wrapper: label creation with caching and message insert.
Uses users.messages.insert (not send). Wraps API calls with exponential backoff.
"""

import base64
import time
from pathlib import Path
from typing import Any

from googleapiclient.discovery import Resource
from googleapiclient.errors import HttpError

# Backoff: 1, 2, 4, 8, 16, 32, 64 seconds; max 7 retries
MAX_RETRIES = 7
INITIAL_DELAY = 1
MAX_DELAY = 64

_label_cache: dict[str, str] = {}


def _with_backoff(fn):
    """Decorator: retry on 403/429 with exponential backoff."""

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


def get_or_create_label(service: Resource, label_path: str) -> str:
    """
    Resolve or create a (possibly nested) Gmail label by path (e.g. 'Work/2023').
    Uses an in-memory cache to avoid redundant API calls.
    Returns the Gmail label ID.
    """
    global _label_cache
    path = label_path.strip().strip("/")
    if not path:
        raise ValueError("label_path must be non-empty")
    if path in _label_cache:
        return _label_cache[path]

    segments = path.split("/")
    built = []
    for i in range(1, len(segments) + 1):
        sub_path = "/".join(segments[:i])
        if sub_path in _label_cache:
            built.append(_label_cache[sub_path])
            continue
        label_id = _find_or_create_label(service, sub_path)
        _label_cache[sub_path] = label_id
        built.append(label_id)

    return _label_cache[path]


@_with_backoff
def _list_labels(service: Resource) -> list[dict[str, Any]]:
    result = service.users().labels().list(userId="me").execute()
    return result.get("labels", [])


@_with_backoff
def _create_label(service: Resource, name: str) -> dict[str, Any]:
    return service.users().labels().create(userId="me", body={"name": name}).execute()


def _find_or_create_label(service: Resource, name: str) -> str:
    labels = _list_labels(service)
    for lab in labels:
        if lab.get("name") == name and lab.get("type") == "user":
            return lab["id"]
    created = _create_label(service, name)
    return created["id"]


def insert_message(
    service: Resource,
    eml_file_path: str,
    label_ids: list[str],
) -> dict[str, Any]:
    """
    Insert an .eml file into Gmail via users.messages.insert.
    Reads the file as binary (RFC 2822), base64url-encodes it, applies label_ids.
    Messages are inserted as READ (UNREAD is not in label_ids).
    Uses internalDateSource='dateHeader' so Gmail shows the date from the EML Date header.
    """
    path = Path(eml_file_path)
    raw_bytes = path.read_bytes()
    raw_b64 = base64.urlsafe_b64encode(raw_bytes).decode("ascii").rstrip("=")

    body: dict[str, Any] = {
        "raw": raw_b64,
        "labelIds": list(label_ids),
    }
    # internalDateSource='dateHeader' (in _insert_message_call) tells Gmail to use
    # the Date header from the raw message for display/sort order
    return _insert_message_call(service, body)


def insert_message_from_bytes(
    service: Resource,
    raw_bytes: bytes,
    label_ids: list[str],
) -> dict[str, Any]:
    """
    Insert a raw RFC 2822 message (bytes) into Gmail.
    Used for rebuilt messages (e.g. after stripping oversized attachments).
    """
    raw_b64 = base64.urlsafe_b64encode(raw_bytes).decode("ascii").rstrip("=")
    body: dict[str, Any] = {
        "raw": raw_b64,
        "labelIds": list(label_ids),
    }
    return _insert_message_call(service, body)


@_with_backoff
def _insert_message_call(service: Resource, body: dict[str, Any]) -> dict[str, Any]:
    # internalDateSource='dateHeader' makes Gmail use the Date header from the raw message
    return (
        service.users()
        .messages()
        .insert(userId="me", body=body, internalDateSource="dateHeader")
        .execute()
    )
