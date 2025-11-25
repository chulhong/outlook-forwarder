import os
import argparse
import smtplib
from email import message_from_binary_file
from email.mime.message import MIMEMessage

# --- Configuration ---
EML_ROOT = "./mails"          # Root folder for your .eml files
FORWARD_TO = "chulhong.min.belllabs@gmail.com"                 # Backup Gmail address
SENDER = "chulhong.min.belllabs@gmail.com"                     # Same as above in most cases
GMAIL_APP_PASSWORD = "rnwy jzwj qybu igac"    # App password from Google

SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587

# Log file to track which files have already been sent
SENT_LOG = os.path.join(EML_ROOT, "sent_log.txt")


def load_sent_log():
    if not os.path.exists(SENT_LOG):
        return set()
    sent = set()
    with open(SENT_LOG, "r", encoding="utf-8") as f:
        for line in f:
            name = line.strip()
            if name:
                sent.add(name)
    return sent


def append_to_sent_log(rel_path):
    with open(SENT_LOG, "a", encoding="utf-8") as f:
        f.write(rel_path + "\n")


def gather_eml_files(root_folder):
    results = []
    for dirpath, dirnames, filenames in os.walk(root_folder):
        for filename in filenames:
            if filename.lower().endswith(".eml"):
                full_path = os.path.join(dirpath, filename)
                rel_path = os.path.relpath(full_path, root_folder)
                results.append((full_path, rel_path))
    return results


def send_original_raw(full_path, rel_path):
    with open(full_path, "rb") as f:
        msg = message_from_binary_file(f)

    folder_part = os.path.dirname(rel_path)
    if folder_part == "":
        folder_part = "ROOT"

    # Add a custom header for Gmail filters
    msg.add_header("X-Backup-Folder", folder_part)

    raw_data = msg.as_bytes()

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
        server.starttls()
        server.login(SENDER, GMAIL_APP_PASSWORD)
        server.sendmail(SENDER, FORWARD_TO, raw_data)

    print(f"[RAW] Sent: {rel_path} (folder: {folder_part})")


def send_forward_mode(full_path, rel_path):
    with open(full_path, "rb") as f:
        original_msg = message_from_binary_file(f)

    folder_part = os.path.dirname(rel_path)
    if folder_part == "":
        folder_part = "ROOT"

    forward_msg = MIMEMessage(original_msg)
    forward_msg["Subject"] = "FWD: " + original_msg.get("Subject", "(no subject)")
    forward_msg["From"] = SENDER
    forward_msg["To"] = FORWARD_TO
    forward_msg.add_header("X-Backup-Folder", folder_part)

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
        server.starttls()
        server.login(SENDER, GMAIL_APP_PASSWORD)
        server.send_message(forward_msg)

    print(f"[FWD] Sent: {rel_path} (folder: {folder_part})")


def main():
    parser = argparse.ArgumentParser(
        description="Forward .eml email files via SMTP"
    )
    parser.add_argument(
        "--forward_mode",
        action="store_true",
        help="Wrap messages as 'FWD: ...' instead of sending raw messages (default: False)"
    )
    args = parser.parse_args()

    forward_mode = args.forward_mode

    eml_files = gather_eml_files(EML_ROOT)
    if not eml_files:
        print("No .eml files found.")
        return

    sent_files = load_sent_log()
    print(f"Found {len(eml_files)} .eml files. Already sent: {len(sent_files)}")

    to_send = [(full, rel) for (full, rel) in eml_files if rel not in sent_files]
    if not to_send:
        print("Nothing to send. All files already processed.")
        return

    print(f"Remaining to send: {len(to_send)} files.")
    print(f"Mode: {'FWD (forward mode)' if forward_mode else 'RAW (original mode)'}")

    for full_path, rel_path in to_send:
        try:
            if forward_mode:
                send_forward_mode(full_path, rel_path)
            else:
                send_original_raw(full_path, rel_path)

            append_to_sent_log(rel_path)

        except Exception as e:
            print(f"Error sending {rel_path}: {e}")

    print("Done.")


if __name__ == "__main__":
    main()