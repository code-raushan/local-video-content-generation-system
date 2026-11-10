"""Model catalog and opt-in downloads exposed to the studio UI."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from . import local_models
from .config import ROOT, VAR

_LOCK = threading.Lock()
_THREAD: threading.Thread | None = None
_STATE = VAR / "model_install.json"
_LOG = VAR / "logs" / "models.log"

_CATALOG: list[dict[str, Any]] = [
    {
        "id": "ltx",
        "name": "LTX-2.3 q4 + Gemma 3",
        "kind": "video",
        "size_gb": 27,
        "note": "Image-to-video hero clips. Needs both transformer pack and text encoder.",
        "ready": lambda: local_models.status().get("ltx", False),
        "commands": [
            ["scripts/fetch_model.py", "dgrauet/ltx-2.3-mlx-q4", "models/ltx-2.3-q4",
             "transformer-distilled.safetensors", "connector.safetensors",
             "vae_decoder.safetensors", "vae_encoder.safetensors", "vocoder.safetensors",
             "audio_vae.safetensors", "spatial_upscaler_x2_v1_1*",
             "temporal_upscaler_x2_v1_0*", "*.json"],
            ["scripts/fetch_model.py", "mlx-community/gemma-3-12b-it-4bit", "models/gemma-3-12b-4bit"],
        ],
    },
    {
        "id": "flux",
        "name": "FLUX.2 klein 4B",
        "kind": "image",
        "size_gb": 4.3,
        "note": "Local keyframes for every scene.",
        "ready": lambda: local_models.status().get("flux", False),
        "commands": [["scripts/fetch_model.py", "mlx-community/flux2-klein-4b-4bit", "models/flux2-klein-4b-4bit"]],
    },
    {
        "id": "flux9b",
        "name": "FLUX.2 klein 9B",
        "kind": "image",
        "size_gb": 9.5,
        "note": "Higher-detail keyframes. Preferred automatically when installed.",
        "ready": lambda: (ROOT / "models/flux2-klein-9b-4bit/transformer/model.safetensors.index.json").exists(),
        "commands": [["scripts/fetch_model.py", "mlx-community/flux2-klein-9b-4bit", "models/flux2-klein-9b-4bit"]],
    },
    {
        "id": "kokoro",
        "name": "Kokoro 82M",
        "kind": "voice",
        "size_gb": 0.4,
        "note": "Local narration; macOS say is the fallback.",
        "ready": lambda: local_models.status().get("kokoro", False),
        "commands": [["scripts/fetch_model.py", "mlx-community/Kokoro-82M-8bit", "models/Kokoro-82M-8bit"]],
    },
    {
        "id": "whisper",
        "name": "Whisper turbo",
        "kind": "timing",
        "size_gb": 1.5,
        "note": "Word-level timing for kinetic captions.",
        "ready": lambda: local_models.status().get("whisper", False),
        "commands": [["scripts/fetch_model.py", "mlx-community/whisper-large-v3-turbo-asr-fp16", "models/whisper-large-v3-turbo"]],
    },
]

_BY_ID = {item["id"]: item for item in _CATALOG}
_PATHS = {
    "ltx": ROOT / "models/ltx-2.3-q4",
    "flux": ROOT / "models/flux2-klein-4b-4bit",
    "flux9b": ROOT / "models/flux2-klein-9b-4bit",
    "kokoro": ROOT / "models/Kokoro-82M-8bit",
    "whisper": ROOT / "models/whisper-large-v3-turbo",
}


def _size(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return round(total / 1e9, 2)


def _read_state() -> dict[str, Any]:
    try:
        return json.loads(_STATE.read_text())
    except Exception:  # noqa: BLE001
        return {}


def status() -> dict[str, Any]:
    state = _read_state()
    items = []
    for item in _CATALOG:
        ready = bool(item["ready"]())
        path = _PATHS[item["id"]]
        installed_gb = _size(path)
        if item["id"] == "ltx":
            installed_gb = round(installed_gb + _size(ROOT / "models/gemma-3-12b-4bit"), 2)
        items.append({
            "id": item["id"],
            "name": item["name"],
            "kind": item["kind"],
            "size_gb": item["size_gb"],
            "installed_gb": installed_gb,
            "note": item["note"],
            "installed": ready,
        })
    active = state.get("status") == "installing"
    return {
        "models": items,
        "installing": state.get("id") if active else None,
        "state": state,
        "disk_free_gb": round(shutil.disk_usage(ROOT).free / 1e9, 1),
    }


def start_install(model_id: str) -> dict[str, Any]:
    global _THREAD
    item = _BY_ID.get(model_id)
    if not item:
        raise KeyError(model_id)
    if item["ready"]():
        return {"ok": True, "already_installed": True}
    with _LOCK:
        if _THREAD and _THREAD.is_alive():
            raise RuntimeError("another model download is already running")
        _STATE.parent.mkdir(parents=True, exist_ok=True)
        _STATE.write_text(json.dumps({
            "id": model_id, "status": "installing",
            "started_at": datetime.now().isoformat(timespec="seconds"),
        }))
        _THREAD = threading.Thread(target=_run_install, args=(item,), daemon=True)
        _THREAD.start()
    return {"ok": True, "model": model_id, "status": "installing"}


def _run_install(item: dict[str, Any]) -> None:
    _LOG.parent.mkdir(parents=True, exist_ok=True)
    ok = True
    try:
        with _LOG.open("a") as log:
            log.write(f"\n=== {item['id']} · {datetime.now().isoformat(timespec='seconds')} ===\n")
            for args in item["commands"]:
                log.write("$ " + " ".join(args) + "\n")
                log.flush()
                result = subprocess.run(
                    [str(ROOT / ".venv/bin/python"), *args], cwd=ROOT,
                    stdout=log, stderr=subprocess.STDOUT,
                )
                if result.returncode != 0:
                    ok = False
                    break
    except Exception as exc:  # noqa: BLE001
        ok = False
        with _LOG.open("a") as log:
            log.write(f"failed: {exc}\n")
    _STATE.write_text(json.dumps({
        "id": item["id"],
        "status": "done" if ok else "failed",
        "finished_at": datetime.now().isoformat(timespec="seconds"),
    }))
