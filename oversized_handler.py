"""
Process EML files that exceed Gmail's 25MB limit.
Strips attachments, uploads them to Google Drive, and rebuilds the message
with a text part containing links to the uploaded files.
"""

import email
from email import policy
from email.generator import BytesGenerator
from email.parser import BytesParser
from io import BytesIO
from typing import Any, List, Optional, Tuple

import drive_api

MAX_RAW_BYTES = 25 * 1024 * 1024  # 25 MB

# Headers to copy from original to rebuilt message
HEADERS_TO_COPY = (
    "Date",
    "From",
    "To",
    "Cc",
    "Bcc",
    "Subject",
    "Message-ID",
    "References",
    "In-Reply-To",
    "Reply-To",
    "X-Mailer",
    "MIME-Version",
    "Content-Type",
)


def _is_attachment(part: email.message.Message) -> bool:
    """True if this part should be treated as an attachment (upload to Drive)."""
    cd = part.get("Content-Disposition")
    if cd:
        cd_lower = cd.split(";")[0].strip().lower()
        if cd_lower == "attachment":
            return True
        if "filename=" in cd.lower():
            return True
    if part.get_filename():
        return True
    return False


def _get_attachments(msg: email.message.Message) -> List[Tuple[str, bytes, str]]:
    """Return list of (filename, payload_bytes, mime_type) for attachment parts."""
    attachments: List[Tuple[str, bytes, str]] = []
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        if not _is_attachment(part):
            continue
        filename = part.get_filename()
        if not filename or not filename.strip():
            filename = "attachment_{}".format(len(attachments) + 1)
        payload = part.get_payload(decode=True)
        if payload is None:
            payload = b""
        mime_type = part.get_content_type() or "application/octet-stream"
        attachments.append((filename.strip(), payload, mime_type))
    return attachments


def _copy_headers(src: email.message.Message, dst: email.message.Message) -> None:
    for name in HEADERS_TO_COPY:
        value = src.get(name)
        if value is not None:
            dst[name] = value


def _build_new_message(
    original: email.message.Message,
    attachment_links: List[Tuple[str, str]],
) -> email.message.Message:
    """Build a new multipart message with original body parts plus a part listing Drive links."""
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText

    new_msg = MIMEMultipart("mixed")
    _copy_headers(original, new_msg)

    # Collect non-attachment parts (body content)
    body_parts: List[email.message.Message] = []
    for part in original.walk():
        if part is original:
            continue
        if part.get_content_maintype() == "multipart":
            continue
        if _is_attachment(part):
            continue
        body_parts.append(part)

    # If original had no explicit body parts, use the root payload if any
    if not body_parts and not original.is_multipart():
        payload = original.get_payload(decode=True)
        if payload:
            try:
                ct = original.get_content_type()
                text_part = MIMEText(payload.decode("utf-8", errors="replace"), _subtype=ct.split("/")[-1] if "/" in ct else "plain", _charset="utf-8")
                body_parts.append(text_part)
            except Exception:
                body_parts.append(MIMEText(payload.decode("latin-1", errors="replace"), "plain", _charset="utf-8"))

    for part in body_parts:
        new_msg.attach(part)

    # Add part with Drive links
    lines = [
        "",
        "The following attachments exceeded Gmail's size limit and were uploaded to Google Drive:",
        "",
    ]
    for filename, link in attachment_links:
        lines.append("  {}: {}".format(filename, link))
    links_text = "\n".join(lines)
    new_msg.attach(MIMEText(links_text, "plain", _charset="utf-8"))

    return new_msg


def _serialize_message(msg: email.message.Message) -> bytes:
    """Serialize message to RFC 2822 bytes."""
    buf = BytesIO()
    gen = BytesGenerator(buf, policy=policy.default)
    gen.flatten(msg)
    return buf.getvalue()


def process_oversized_eml(
    raw_bytes: bytes,
    drive_service: Any,
    folder_id: str,
) -> Optional[bytes]:
    """
    Parse EML, upload attachments to Drive, rebuild message with links.
    Returns new raw message bytes, or None if processing fails (e.g. no attachments, or still too big).
    """
    parser = BytesParser(policy=policy.default)
    try:
        msg = parser.parsebytes(raw_bytes)
    except Exception:
        return None

    attachments = _get_attachments(msg)
    if not attachments:
        return None

    attachment_links: List[Tuple[str, str]] = []
    for filename, payload, mime_type in attachments:
        try:
            _fid, link = drive_api.upload_attachment(
                drive_service, folder_id, payload, filename, mime_type
            )
            attachment_links.append((filename, link))
        except Exception:
            return None

    new_msg = _build_new_message(msg, attachment_links)
    new_raw = _serialize_message(new_msg)

    if len(new_raw) > MAX_RAW_BYTES:
        return None
    return new_raw
