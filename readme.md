<p align="center">
  <img src="https://img.shields.io/badge/python-3.8%2B-blue" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/outlook-.eml-green" alt=".eml files">
  <img src="https://img.shields.io/badge/gmail-app--password-red" alt="Gmail App Password">
</p>

<h1 align="center">📤 Outlook Forwarder</h1>

<p align="center">
  <b>Effortlessly migrate and back up your Outlook mail to Gmail—<br>auto-labelled and organized forever.</b>
</p>

---

## ✨ Features

- 🔍 **Recursive scan:** Walks your entire `.eml` export, keeping folder structure.
- 📬 **Gmail forwarding:** Sends every message to your backup Gmail with all content and attachments preserved.
- 🏷️ **Smart header tagging:** Adds a custom header with the original folder path for Gmail filters and auto-labels.
- 💾 **Resumable:** Remembers sent files in `sent_log.txt`—run safely until done.

---

## 🚦 How It Works (Overview)

1. **Export Outlook mail as `.eml` files**
2. **Organize `.eml` files into folders** (mimic original mailbox structure)
3. **Configure Gmail filters** using the script’s X-Backup-Folder header
4. **Run the script** to transfer and label everything automagically

_Detailed instructions below!_

---

## 1️⃣ Exporting Outlook Emails as `.eml` Files (macOS)

> _These steps assume Outlook on macOS._  
> _(If you're using Windows, the steps may differ slightly.)_

1. **Open Outlook** and go to the folder you want to back up.
2. In View settings, **disable “Show as Conversations”** (turn off email grouping by conversation).
3. Select all emails to export:
   - Click inside the list and press <kbd>Cmd</kbd> + <kbd>A</kbd>.
4. **Drag & drop** the selected emails to your Desktop.
5. That’s it! macOS creates one `.eml` file per message.

---

## 2️⃣ Organizing Exported `.eml` Files

Make a nested directory for your export, e.g.:

```
OutlookExport/
  Work/
    Bella/
      2023/
        mail1.eml
        mail2.eml
    Management/
      mail3.eml
  Personal/
    Family/
      mail4.eml
    Finance/
      mail5.eml
```

The script automatically reads the **relative folder path** for each email and writes it into the `X-Backup-Folder` header.

---

## 3️⃣ Setting Up Gmail for Auto-Labelling

#### What does the script do?

For each email, it adds a header like:

```
X-Backup-Folder: Work/Bella/2023
```

This lets Gmail filters label your mails based on their original folder automatically.

### 🔐 3.1 Gmail App Password Setup

1. Enable **2-Step Verification** on your Google Account.
2. Create a new **App Password** for this script.
3. Use it as your Gmail password in the script.

### 🏷️ 3.2 Creating Gmail Filters

1. In Gmail, go to **Settings → Filters → Create new filter**.
2. In **Has the words**, put (as an example):

   ```
   X-Backup-Folder: Work/Bella
   ```

3. Choose **Apply the label**, then select or create a suitable label.

Repeat for each top-level folder you'd like to label.

---

## 4️⃣ Running the Script

#### 🛠️ Requirements

- Python 3.8 or newer
- Gmail account with app password access

#### ⚙️ Configure the Script

Set these in your script file (ex: `outlook_teleporter.py`):

```python
EML_ROOT = "/path/to/OutlookExport"
FORWARD_TO = "your-backup@gmail.com"
SENDER = "forwarder@yourdomain.com"
GMAIL_APP_PASSWORD = "your-app-password"
FORWARD_MODE = "attach"  # or "inline"
```

#### 🚀 Run it:

```bash
python3 forward_emls.py
```

---

## 🔄 Incremental Sending

- All sent messages are logged in `sent_log.txt`.
- If interrupted, just re-run the script—it’ll pick up where it left off.

---

## 📄 License

Choose your preferred license (MIT, Apache, etc.)

---

