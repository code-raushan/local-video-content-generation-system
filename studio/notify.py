"""Optional outbound notifications (Telegram) and Drive export (rclone).

Everything is opt-in via env. Failures are logged, never fatal.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from .config import ROOT, VAR

_CALLBACK_LOCK = threading.Lock()
_POLLER: threading.Thread | None = None
_POLLER_LOCK = threading.Lock()


def _telegram() -> tuple[str, str, str]:
    return (
        os.getenv("STUDIO_TELEGRAM_TOKEN", ""),
        os.getenv("STUDIO_TELEGRAM_CHAT", ""),
        os.getenv("STUDIO_PUBLIC_URL", "").rstrip("/"),
    )


def _callback_path() -> Path:
    path = VAR / "telegram_callbacks.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _register_callback(project_id: str, gate: str) -> str:
    token = hashlib.sha256(f"{project_id}:{gate}".encode()).hexdigest()[:12]
    with _CALLBACK_LOCK:
        path = _callback_path()
        try:
            data = json.loads(path.read_text()) if path.exists() else {}
        except json.JSONDecodeError:
            data = {}
        data[token] = {"project_id": project_id, "gate": gate}
        if len(data) > 500:
            data = dict(list(data.items())[-500:])
        path.write_text(json.dumps(data, indent=2, sort_keys=True))
    return token


def _resolve_callback(token: str) -> dict[str, str] | None:
    with _CALLBACK_LOCK:
        path = _callback_path()
        try:
            data = json.loads(path.read_text()) if path.exists() else {}
        except json.JSONDecodeError:
            return None
    entry = data.get(token)
    return entry if isinstance(entry, dict) else None


def _keyboard(token: str, gate: str) -> str:
    return json.dumps({
        "inline_keyboard": [[
            {"text": f"Approve gate {gate.upper()}", "callback_data": f"gate|{token}|{gate}|approve"},
            {"text": "Reject", "callback_data": f"gate|{token}|{gate}|reject"},
        ]]
    })


def parse_callback(data: str) -> tuple[str, str, str] | None:
    parts = (data or "").split("|")
    if len(parts) != 4 or parts[0] != "gate" or parts[2] not in ("a", "b"):
        return None
    if parts[3] not in ("approve", "reject"):
        return None
    return parts[1], parts[2], "approved" if parts[3] == "approve" else "rejected"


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
                        data={
                            "chat_id": chat, "caption": text, "parse_mode": "Markdown",
                            "reply_markup": _keyboard(_register_callback(project_id, gate), gate),
                        },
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
                        data={
                            "chat_id": chat, "caption": text, "parse_mode": "Markdown",
                            "reply_markup": _keyboard(_register_callback(project_id, gate), gate),
                        },
                        files={"video": fh},
                        timeout=120,
                    )
                    return
        httpx.post(
            f"{base}/sendMessage",
            data={
                "chat_id": chat, "text": text, "parse_mode": "Markdown",
                "reply_markup": _keyboard(_register_callback(project_id, gate), gate),
            },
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
        "telegram_poller": bool(_POLLER and _POLLER.is_alive()),
        "public_url": public or None,
        "rclone": bool(os.getenv("STUDIO_RCLONE_REMOTE")) and shutil.which("rclone") is not None,
    }


def _answer_callback(base: str, callback_id: str, text: str) -> None:
    try:
        httpx.post(f"{base}/answerCallbackQuery",
                   data={"callback_query_id": callback_id, "text": text}, timeout=20)
    except Exception:  # noqa: BLE001
        pass


def _handle_update(update: dict[str, Any], base: str, chat: str) -> None:
    from . import db, pipeline

    query = update.get("callback_query") or {}
    data = query.get("data") or ""
    parsed = parse_callback(data)
    if not parsed:
        return
    token, gate, decision = parsed
    message = query.get("message") or {}
    chat_id = str((message.get("chat") or {}).get("id", ""))
    if str(chat_id) != str(chat):
        _answer_callback(base, str(query.get("id", "")), "Not allowed")
        return
    entry = _resolve_callback(token)
    if not entry:
        _answer_callback(base, str(query.get("id", "")), "Expired")
        return
    project_id = str(entry.get("project_id"))
    try:
        pipeline.approve(project_id, gate, decision, "Telegram")
        text = f"Gate {gate.upper()} {decision} · {project_id}"
        _answer_callback(base, str(query.get("id", "")), f"Gate {gate.upper()} {decision}")
    except Exception as exc:  # noqa: BLE001
        text = f"Gate {gate.upper()} failed: {exc}"
        _answer_callback(base, str(query.get("id", "")), text[:180])
    db.add_event(project_id, f"gate_{gate}", text, "info" if decision == "approved" else "warn")
    try:
        httpx.post(f"{base}/sendMessage", data={"chat_id": chat, "text": text}, timeout=20)
        httpx.post(f"{base}/editMessageReplyMarkup", data={
            "chat_id": chat,
            "message_id": str(message.get("message_id", "")),
            "reply_markup": json.dumps({"inline_keyboard": []}),
        }, timeout=20)
    except Exception:  # noqa: BLE001
        pass


def _poll_loop() -> None:
    token, chat, _ = _telegram()
    base = f"https://api.telegram.org/bot{token}"
    offset_path = VAR / "telegram_offset.json"
    try:
        offset = int(json.loads(offset_path.read_text()).get("offset", 0))
    except Exception:  # noqa: BLE001
        offset = 0
    while True:
        try:
            response = httpx.get(
                f"{base}/getUpdates",
                params={"timeout": 25, "offset": offset,
                        "allowed_updates": json.dumps(["callback_query"])},
                timeout=40,
            )
            payload = response.json()
        except Exception:  # noqa: BLE001
            time.sleep(10)
            continue
        updates = payload.get("result") or []
        for update in updates:
            offset = max(offset, int(update.get("update_id", 0)) + 1)
            try:
                _handle_update(update, base, chat)
            except Exception:  # noqa: BLE001
                continue
        if updates:
            offset_path.write_text(json.dumps({"offset": offset}))


def start_poller() -> None:
    """Start the Telegram callback poller once per process."""
    from .config import settings

    if not settings().get("automation", {}).get("telegram_enabled", False):
        return
    token, chat, _ = _telegram()
    if not (token and chat):
        return
    global _POLLER
    with _POLLER_LOCK:
        if _POLLER and _POLLER.is_alive():
            return
        _POLLER = threading.Thread(target=_poll_loop, name="telegram-poller", daemon=True)
        _POLLER.start()
