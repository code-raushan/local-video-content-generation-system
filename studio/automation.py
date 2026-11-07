"""Opt-in background automation. Everything is off by default."""
from __future__ import annotations

import json
import subprocess
import threading
import time
from datetime import datetime

from .config import ROOT, VAR, settings

_THREAD: threading.Thread | None = None
_LOCK = threading.Lock()
_STATE = VAR / "nightly_last.json"


def _already_ran(date: str) -> bool:
    try:
        return json.loads(_STATE.read_text()).get("date") == date
    except Exception:  # noqa: BLE001
        return False


def _mark_ran(date: str) -> None:
    _STATE.parent.mkdir(parents=True, exist_ok=True)
    _STATE.write_text(json.dumps({"date": date}))


def _loop() -> None:
    while True:
        try:
            automation = settings().get("automation", {})
            now = datetime.now()
            hour = int(automation.get("nightly_hour", 1))
            if (
                automation.get("nightly_enabled", False)
                and now.hour == hour
                and now.minute < 2
                and not _already_ran(now.date().isoformat())
            ):
                log = VAR / "logs" / "nightly.log"
                log.parent.mkdir(parents=True, exist_ok=True)
                with log.open("a") as handle:
                    subprocess.Popen(
                        [str(ROOT / "scripts/nightly.sh")],
                        cwd=ROOT, stdout=handle, stderr=handle,
                    )
                _mark_ran(now.date().isoformat())
        except Exception:  # noqa: BLE001
            pass
        time.sleep(30)


def start_scheduler() -> None:
    """Start the in-process nightly scheduler once. It is idle when disabled."""
    global _THREAD
    with _LOCK:
        if _THREAD and _THREAD.is_alive():
            return
        _THREAD = threading.Thread(target=_loop, name="nightly-scheduler", daemon=True)
        _THREAD.start()
