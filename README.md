# EML to Gmail Migration Tool

A Python tool to migrate large numbers of local `.eml` backup files into a Gmail account. It supports **resume after interruption**, **API rate-limit handling**, **oversized-file skipping**, and **folder-to-label mapping** so your directory structure becomes nested Gmail labels.

## Features

- **Resumable**: Tracks successfully uploaded files in `success_list.json` and skips them on subsequent runs.
- **Rate-limit safe**: Exponential backoff (1s → 64s, up to 7 retries) on Gmail API 403/429 errors.
- **Size guard**: Skips files over 25 MB (Gmail API limit) and logs them to `error_log.txt`.
- **Label mapping**: Local folders map to nested Gmail labels (e.g. `Backup/Work/2023/mail.eml` → label `Work/2023`).
- **Stable auth**: Uses OAuth 2.0 with automatic token refresh for long-running jobs.
- **Insert-only**: Uses `users.messages.insert` (not send) so original metadata (sender, date, etc.) is preserved; all messages are marked as READ.

## Requirements

- **Python 3.10+**
- A Google Cloud project with the **Gmail API** enabled and an **OAuth 2.0 Desktop** client (for `credentials.json`).

## Installation

1. **Clone or download** this repository.

2. **Create and activate a virtual environment** (recommended):

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   ```

3. **Install dependencies**:

   ```bash
   pip install -r requirements.txt
   ```

4. **Obtain Google OAuth credentials** (see [Google Cloud setup](#google-cloud-setup)) and place `credentials.json` in the project root.

## Google Cloud Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create or select a project.
3. Enable the **Gmail API**: APIs & Services → Library → search “Gmail API” → Enable.
4. Create OAuth credentials:
   - APIs & Services → Credentials → Create Credentials → **OAuth client ID**.
   - Application type: **Desktop app**.
   - Download the JSON and save it as **`credentials.json`** in this project’s root directory.
5. On first run, the script will open a browser for you to sign in; it will then save a **`token.json`** so you don’t have to sign in again (and it will refresh the token automatically when it expires).

**Important**: Do not commit `credentials.json` or `token.json`; they are listed in `.gitignore`.

## Usage

**Basic** (migrate from the default folder `eml_backup`):

```bash
python main.py
```

**Specify the root directory** containing your `.eml` files:

```bash
python main.py --root /path/to/your/eml/backups
```

**Dry run** (list files and their label mapping, no API calls):

```bash
python main.py --root /path/to/eml --dry-run
```

### Options

| Option       | Description |
|-------------|-------------|
| `--root`    | Root directory containing `.eml` files (default: `eml_backup`). |
| `--dry-run` | Only list files and label paths; do not call the Gmail API. |

## How It Works

1. **Authentication** (`auth.py`): Loads `credentials.json`, uses or creates `token.json`, and refreshes the access token when needed.
2. **State** (`state_manager.py`): Loads `success_list.json` (set of already-uploaded absolute paths). After each successful upload, the path is appended and the file is written immediately (atomic write) so you can resume safely.
3. **Walk**: The script discovers all `*.eml` files under `--root` (sorted for stable resume behavior).
4. **Per file**:
   - Skip if the absolute path is already in `success_list.json`.
   - If size &gt; 25 MB, log to `error_log.txt` and skip.
   - Compute the Gmail label from the file’s parent path (e.g. `Backup/Work/2023/mail.eml` → label `Work/2023`; files in the root of `--root` get label `Imported`).
   - Get or create the label (with in-memory caching), then call Gmail `users.messages.insert` with that label. Messages are inserted as READ; original date is preserved when possible.
   - On success: append path to `success_list.json` and save. On failure: log to `error_log.txt` (after retries with exponential backoff).

## Project Layout

```
outlook-forwarder/
├── auth.py              # OAuth 2.0 and token refresh
├── state_manager.py     # success_list.json and error_log.txt
├── gmail_api.py        # Labels and message insert (with backoff)
├── main.py             # CLI and migration loop
├── requirements.txt
├── credentials.json    # You provide (from Google Cloud)
├── token.json          # Created/updated by auth
├── success_list.json   # Created at runtime (resume state)
└── error_log.txt       # Created at runtime (skipped/failed files)
```

## State and Log Files

- **`success_list.json`**: JSON array of absolute paths of successfully uploaded `.eml` files. Updated after each successful insert. Safe to keep across runs for resume.
- **`error_log.txt`**: Tab-separated lines: `file_path\treason`. Contains paths skipped (e.g. over 25 MB) or failed after retries.

You can delete `success_list.json` to re-upload everything (duplicates will appear in Gmail). Do not edit it while the script is running.

## Troubleshooting

- **“Credentials file not found”**: Place `credentials.json` in the project root (or the directory from which you run `main.py`).
- **“Rate Limit Exceeded” / 429**: The script retries with exponential backoff. If you still hit limits, run in smaller batches or space out runs.
- **Files over 25 MB**: They are skipped and logged in `error_log.txt`. You’ll need to handle them separately (e.g. split or compress).
- **Resume**: If the script stops (crash, Ctrl+C), run the same command again; it will skip files already in `success_list.json` and continue with the rest.

## License

See [LICENSE](LICENSE).
