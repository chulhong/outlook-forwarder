"""
State and log manager for EML migration.
Maintains success_list.json for resume capability and error_log.txt for skipped/failed files.
Not thread-safe; intended for single-threaded use in main.py.
"""

import json
from pathlib import Path
from typing import Optional, Set

SUCCESS_LIST_FILE = Path("success_list.json")
ERROR_LOG_FILE = Path("error_log.txt")

# In-memory list of successful paths; written to disk after every save_success
_success_list: list[str] = []
_initialized = False


def _ensure_loaded(success_path: Path) -> None:
    """Load success list from disk once if not yet loaded."""
    global _success_list, _initialized
    if _initialized:
        return
    if success_path.exists():
        try:
            with open(success_path, "r") as f:
                data = json.load(f)
            _success_list = data if isinstance(data, list) else []
        except (json.JSONDecodeError, TypeError):
            _success_list = []
    else:
        _success_list = []
    _initialized = True


def load_state(
    success_path: Optional[Path] = None,
) -> Set[str]:
    """
    Load the set of already-processed (successful) file paths.
    Returns a set for O(1) membership checks. Missing or invalid file returns empty set.
    """
    path = success_path or SUCCESS_LIST_FILE
    _ensure_loaded(path)
    return set(_success_list)


def save_success(
    file_path: str,
    success_path: Optional[Path] = None,
) -> None:
    """
    Append the successful file path to the list and write success_list.json immediately.
    Uses atomic write (temp file + rename) to avoid corruption on crash.
    """
    path = success_path or SUCCESS_LIST_FILE
    _ensure_loaded(path)
    abs_path = str(Path(file_path).resolve())
    if abs_path in _success_list:
        return
    _success_list.append(abs_path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w") as f:
        json.dump(_success_list, f, indent=0)
    tmp.rename(path)


def log_error(
    file_path: str,
    reason: str,
    error_log_path: Optional[Path] = None,
) -> None:
    """
    Append a failed/skipped file and reason to error_log.txt.
    Flushes after each write so entries are persisted immediately.
    """
    path = error_log_path or ERROR_LOG_FILE
    with open(path, "a") as f:
        f.write(f"{file_path}\t{reason}\n")
        f.flush()
