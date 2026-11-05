"""Optional outbound notifications (Telegram) and Drive export (rclone).

Everything is opt-in via env. Failures are logged, never fatal.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

import httpx

from .config import ROOT


def _telegram() -> tuple[str, str, str]:
    return (
        os.getenv("STUDIO_TELEGRAM_TOKEN", ""),
        os.getenv("STUDIO_TELEGRAM_CHAT", ""),
        os.getenv("STUDIO_PUBLIC_URL", "").rstrip("/"),
    )


def notify_gate(project_id: str, gate: str) -> None:
    """Fire-and-forget approval card."""
    token, chat, public = _telegram()
    if not (token and chat):
        return
    threading.Thread(
        target=_send_gate_sync, args=(project_id, gate, token, chat, public), daemon=True
    ).start()


def _send_gate_sync(project_id: str, gate: str, token: str, chat: str, public: str) -> None:
    from . import db

    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    if not project:
        return
    directory = ROOT / "projects" / project["slug"]
    label = "script + keyframes" if gate == "a" else "final cut"
    text = (
        f"*{project['title']}*\n"
        f"Gate {gate.upper()} · {label}\n"
        f"`{project_id}`\n\n"
        "Approve or request changes in Studio."
    )
    if public:
        text += f"\n{public}/#/p/{project_id}"

    base = f"https://api.telegram.org/bot{token}"
    try:
        if gate == "a":
            image = directory / "stills" / "scene_01.jpg"
            if image.exists():
                with image.open("rb") as fh:
                    httpx.post(
                        f"{base}/sendPhoto",
                        data={"chat_id": chat, "caption": text, "parse_mode": "Markdown"},
                        files={"photo": fh},
                        timeout=30,
                    )
                    return
        if gate == "b":
            video = directory / "renders" / "preview.mp4"
            if video.exists():
                with video.open("rb") as fh:
                    httpx.post(
                        f"{base}/sendVideo",
                        data={"chat_id": chat, "caption": text, "parse_mode": "Markdown"},
                        files={"video": fh},
                        timeout=120,
                    )
                    return
        httpx.post(
            f"{base}/sendMessage",
            data={"chat_id": chat, "text": text, "parse_mode": "Markdown"},
            timeout=20,
        )
    except Exception as exc:  # noqa: BLE001
        from . import db as dbmod

        dbmod.add_event(project_id, "notify", f"Telegram failed: {exc}", "warn")


def notify_failure(project_id: str, stage: str, message: str) -> None:
    token, chat, _ = _telegram()
    if not (token and chat):
        return
    try:
        httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat, "text": f"Studio failed at {stage}\n{message[:400]}"},
            timeout=20,
        )
    except Exception:  # noqa: BLE001
        pass


def export_master(project_id: str) -> None:
    """Copy the master + sidecars to the configured rclone remote, in the background."""
    remote = os.getenv("STUDIO_RCLONE_REMOTE", "").strip()
    if not remote or not shutil.which("rclone"):
        return
    from . import db

    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    if not project:
        return
    directory = ROOT / "projects" / project["slug"]
    files = ["renders/final.mp4", "cover.jpg", "caption.txt", "hashtags.txt",
             "subtitles.srt", "manifest.json"]
    existing = [str(directory / f) for f in files if (directory / f).exists()]
    if not existing:
        return

    def _copy() -> None:
        destination = f"{remote}/{project['channel']}/{project['slug']}"
        result = subprocess.run(
            ["rclone", "copy", "--files-from-raw", "-", str(directory), destination],
            input="\n".join(files), text=True, capture_output=True,
        )
        level = "info" if result.returncode == 0 else "warn"
        db.add_event(project_id, "export",
                     f"Drive export {'ok' if result.returncode == 0 else result.stderr[-200:]}",
                     level)

    threading.Thread(target=_copy, daemon=True).start()


def status() -> dict[str, Any]:
    token, chat, public = _telegram()
    return {
        "telegram": bool(token and chat),
        "public_url": public or None,
        "rclone": bool(os.getenv("STUDIO_RCLONE_REMOTE")) and shutil.which("rclone") is not None,
    }
