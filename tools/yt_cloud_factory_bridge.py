"""
AURA-OS Telegram Bridge -> Tea Kadai Bench Cloud YouTube Factory Controller.
Allows Mukil to add topics to the live Google Topic Sheet and trigger Cloud Short/Full Video runs directly from Telegram!
"""
import csv
import io
import json
import os
import urllib.request
from pathlib import Path

TOPIC_SHEET_ID = os.getenv("TOPIC_SHEET_ID", "1nlRuR9L1ObEJ_ZILzwfN5kkHSjvqlMfE2Y6V6Dd811I")
TOPIC_SHEET_URL = f"https://docs.google.com/spreadsheets/d/{TOPIC_SHEET_ID}/edit"
GH_OWNER = "Mukil630"
GH_REPO = "tea-kadai-bench-cloud-factory"
HEADERS = ["ID", "Type", "Style", "Topic", "Status", "YouTube_URL", "Video_ID", "Published_IST", "Notes"]


def _get_drive():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    raw = os.getenv("GOOGLE_DRIVE_TOKEN_JSON", "").strip()
    if raw:
        creds = Credentials.from_authorized_user_info(json.loads(raw))
    else:
        p = Path("/home/mukil/jarvis-core/storage/vault/google_drive_token.json")
        if not p.exists():
            return None
        creds = Credentials.from_authorized_user_file(str(p))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds)


def _read_rows():
    drive = _get_drive()
    if drive is None:
        return None
    data = drive.files().export(fileId=TOPIC_SHEET_ID, mimeType="text/csv").execute().decode("utf-8-sig")
    rows = []
    for row in csv.DictReader(io.StringIO(data)):
        clean = {h: (row.get(h) or "").strip() for h in HEADERS}
        if clean["Topic"] or clean["ID"]:
            rows.append(clean)
    return rows


def _write_rows(rows):
    from googleapiclient.http import MediaIoBaseUpload
    drive = _get_drive()
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=HEADERS)
    w.writeheader()
    for r in rows:
        w.writerow({h: r.get(h, "") for h in HEADERS})
    media = MediaIoBaseUpload(io.BytesIO(buf.getvalue().encode("utf-8")), mimetype="text/csv", resumable=False)
    drive.files().update(fileId=TOPIC_SHEET_ID, media_body=media).execute()


def add_topic_from_telegram(video_type: str, style: str, topic: str) -> str:
    topic = (topic or "").strip()
    if not topic:
        return f"Usage: /addshort <topic> or /addvideo <topic> or /add3d <topic>\nSheet: {TOPIC_SHEET_URL}"
    rows = _read_rows()
    if rows is None:
        return (
            "Cloud Drive token env missing on this node. Direct-ah Google Sheet-la add pannunga Boss:\n"
            f"{TOPIC_SHEET_URL}"
        )
    prefix = "S" if video_type == "SHORT" else "L"
    max_n = 0
    for r in rows:
        rid = r.get("ID", "")
        if rid.startswith(prefix) and rid[1:].isdigit():
            max_n = max(max_n, int(rid[1:]))
    new_id = f"{prefix}{max_n + 1:02d}"
    rows.append({
        "ID": new_id,
        "Type": video_type,
        "Style": style,
        "Topic": topic,
        "Status": "PENDING",
        "YouTube_URL": "",
        "Video_ID": "",
        "Published_IST": "",
        "Notes": "Added via AURA-OS Telegram",
    })
    _write_rows(rows)
    return (
        f"Topic Queued [{new_id}] ({video_type} | {style})!\n"
        f"Topic: {topic}\n"
        f"Schedule: {'8:00 AM IST' if video_type == 'SHORT' else '7:00 PM IST'}\n"
        f"Sheet: {TOPIC_SHEET_URL}"
    )


def get_queue_summary() -> str:
    rows = _read_rows()
    if rows is None:
        return f"Live Topic Sheet: {TOPIC_SHEET_URL}"
    shorts = [r for r in rows if r["Type"].upper() == "SHORT" and r["Status"].upper() == "PENDING"]
    longs = [r for r in rows if r["Type"].upper() == "LONG" and r["Status"].upper() == "PENDING"]
    done = [r for r in rows if r["Status"].upper() in ("PUBLISHED", "SCHEDULED")]

    lines = [
        "Tea Kadai Bench Cloud Factory Queue:",
        f"Published: {len(done)} | Pending Shorts: {len(shorts)} | Pending Full Videos: {len(longs)}",
        "",
        "Next 8:00 AM Shorts:",
    ]
    for r in shorts[:4]:
        lines.append(f"  - [{r['ID']}] ({r['Style']}) {r['Topic'][:60]}")
    lines.append("")
    lines.append("Next 7:00 PM Full Videos:")
    for r in longs[:4]:
        lines.append(f"  - [{r['ID']}] ({r['Style']}) {r['Topic'][:60]}")
    lines.append("")
    lines.append(f"Edit Sheet anytime: {TOPIC_SHEET_URL}")
    return "\n".join(lines)


def trigger_cloud_workflow(video_type: str, publish_now: bool = True, topic: str = "", style: str = "", force: bool = False) -> str:
    gh_tok = os.getenv("GITHUB_TOKEN", "").strip()
    if not gh_tok:
        return "GITHUB_TOKEN env missing on this server — trigger from GitHub Actions directly."
    wf_file = "daily_short_8am.yml" if video_type.upper() == "SHORT" else "daily_long_7pm.yml"
    inputs = {"publish_now": bool(publish_now)}
    if topic:
        inputs["topic"] = topic
    if force:
        inputs["force"] = True
    payload = json.dumps({"ref": "main", "inputs": inputs}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.github.com/repos/{GH_OWNER}/{GH_REPO}/actions/workflows/{wf_file}/dispatches",
        data=payload,
        headers={
            "Authorization": f"token {gh_tok}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "AURA-OS-Telegram/1.0",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        st = r.status
    return (
        f"Cloud Factory Triggered ({video_type}, HTTP {st})!\n"
        f"Actions URL: https://github.com/{GH_OWNER}/{GH_REPO}/actions\n"
        "Render mudinjadhum live YouTube link inga automatic-ah varum Boss!"
    )
