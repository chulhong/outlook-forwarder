"""
Orchestrator for EML to Gmail migration.
Walks .eml backup directory, skips already-processed and oversized files,
maps folder structure to Gmail labels, and inserts messages with resume support.
"""

import argparse
import sys
from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

import auth
import drive_api
import gmail_api
import oversized_handler
import state_manager

MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MB Gmail API limit
DEFAULT_ROOT = Path("eml_backup")
# Gmail reserves "Inbox" and "Sent" as system labels; user labels cannot use those names.
INBOX_FOLDER_LABEL_NAME = "Inbox_Mail"
SENT_FOLDER_LABEL_NAME = "Sent_Mail"


def _label_path_from_file(root: Path, file_path: Path) -> str:
    """Compute Gmail label path from file's relative path (parent directories).
    Replaces folder segment 'Inbox' with Inbox_Mail and 'Sent' with Sent_Mail so the API accepts it.
    """
    try:
        rel = file_path.resolve().relative_to(root.resolve())
    except ValueError:
        rel = file_path
    parent = rel.parent
    if not parent.parts:
        return "Imported"
    parts = []
    for p in parent.parts:
        if p and p.lower() == "inbox":
            parts.append(INBOX_FOLDER_LABEL_NAME)
        elif p and p.lower() == "sent":
            parts.append(SENT_FOLDER_LABEL_NAME)
        else:
            parts.append(p)
    return "/".join(parts)


def _is_under_inbox_folder(root: Path, file_path: Path) -> bool:
    """True if the file lies under a folder named 'Inbox' (case-insensitive)."""
    try:
        rel = file_path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return any(p and p.lower() == "inbox" for p in rel.parent.parts)


def _is_under_sent_folder(root: Path, file_path: Path) -> bool:
    """True if the file lies under a folder named 'Sent' (case-insensitive)."""
    try:
        rel = file_path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return any(p and p.lower() == "sent" for p in rel.parent.parts)


def run(
    root: Path,
    dry_run: bool = False,
) -> None:
    """
    Run migration: walk root for .eml files, skip if in success state or > 25MB,
    get/create label from folder path, insert message, save state on success.
    """
    creds = auth.get_credentials()
    service = build("gmail", "v1", credentials=creds)
    drive_service = None  # built on first oversized file
    migration_folder_id = None
    success_set = state_manager.load_state()

    root = root.resolve()
    if not root.is_dir():
        print(f"Root is not a directory: {root}", file=sys.stderr)
        sys.exit(1)

    files = sorted(root.rglob("*.eml"))
    total = len(files)
    skipped = 0
    errors = 0
    done = 0

    for i, path in enumerate(files, 1):
        file_path = path.resolve()
        abs_str = str(file_path)

        if abs_str in success_set:
            skipped += 1
            if i % 500 == 0:
                print(f"[{i}/{total}] Skipped (already done): {path.relative_to(root)}")
            continue

        if file_path.stat().st_size > MAX_FILE_BYTES:
            if dry_run:
                print(f"[{i}/{total}] Would process (oversized, attachments→Drive): {path.relative_to(root)}")
                done += 1
                continue
            # Lazy-init Drive service for oversized handling
            if drive_service is None:
                drive_service = build("drive", "v3", credentials=creds)
                migration_folder_id = drive_api.get_or_create_migration_folder(drive_service)
            # Try: strip attachments, upload to Drive, rebuild message with links
            try:
                raw_bytes = file_path.read_bytes()
                new_raw = oversized_handler.process_oversized_eml(
                    raw_bytes, drive_service, migration_folder_id
                )
                if new_raw is not None:
                    label_path = _label_path_from_file(root, path)
                    label_id = gmail_api.get_or_create_label(service, label_path)
                    label_ids = [label_id]
                    if _is_under_inbox_folder(root, path):
                        label_ids = ["INBOX", label_id]
                    elif _is_under_sent_folder(root, path):
                        label_ids = ["SENT", label_id]
                    gmail_api.insert_message_from_bytes(service, new_raw, label_ids)
                    state_manager.save_success(abs_str)
                    done += 1
                    if i % 100 == 0 or done == 1:
                        print(f"[{i}/{total}] Inserted (oversized, attachments→Drive): {path.relative_to(root)}")
                else:
                    state_manager.log_error(
                        abs_str,
                        "File exceeds 25MB and could not be processed (no attachments or still too large)",
                    )
                    errors += 1
            except Exception as e:
                state_manager.log_error(abs_str, "File exceeds 25MB: " + str(e))
                errors += 1
            continue

        label_path = _label_path_from_file(root, path)
        if dry_run:
            print(f"[{i}/{total}] Would process: {path.relative_to(root)} -> label {label_path!r}")
            done += 1
            continue

        try:
            label_id = gmail_api.get_or_create_label(service, label_path)
            # Add INBOX/SENT system label when the file is under an "Inbox" or "Sent" folder
            label_ids = [label_id]
            if _is_under_inbox_folder(root, path):
                label_ids = ["INBOX", label_id]
            elif _is_under_sent_folder(root, path):
                label_ids = ["SENT", label_id]
            gmail_api.insert_message(service, abs_str, label_ids)
            state_manager.save_success(abs_str)
            done += 1
            if i % 100 == 0 or done == 1:
                print(f"[{i}/{total}] Inserted: {path.relative_to(root)}")
        except HttpError as e:
            state_manager.log_error(abs_str, str(e))
            errors += 1
        except Exception as e:
            state_manager.log_error(abs_str, str(e))
            errors += 1

    print(f"Done. Inserted: {done}, Skipped (already done): {skipped}, Errors: {errors}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate .eml backup files to Gmail.")
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help=f"Root directory containing .eml files (default: {DEFAULT_ROOT})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only list files and label mapping, do not call API",
    )
    args = parser.parse_args()
    run(root=args.root, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
