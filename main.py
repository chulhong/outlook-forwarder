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
import gmail_api
import state_manager

MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MB Gmail API limit
DEFAULT_ROOT = Path("eml_backup")


def _label_path_from_file(root: Path, file_path: Path) -> str:
    """Compute Gmail label path from file's relative path (parent directories)."""
    try:
        rel = file_path.resolve().relative_to(root.resolve())
    except ValueError:
        rel = file_path
    parent = rel.parent
    if not parent.parts:
        return "Imported"
    return "/".join(parent.parts)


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
            state_manager.log_error(abs_str, "File exceeds 25MB")
            errors += 1
            continue

        label_path = _label_path_from_file(root, path)
        if dry_run:
            print(f"[{i}/{total}] Would process: {path.relative_to(root)} -> label {label_path!r}")
            done += 1
            continue

        try:
            label_id = gmail_api.get_or_create_label(service, label_path)
            # Include INBOX so messages appear in Inbox; they also get the folder label
            gmail_api.insert_message(service, abs_str, ["INBOX", label_id])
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
