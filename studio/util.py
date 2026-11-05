"""Small shared helpers: ids, json io, hashing, subprocess."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from .config import ROOT


def slugify(text: str, max_len: int = 48) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:max_len].strip("-") or "reel"


def new_project_id(title: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d")
    suffix = hashlib.sha1(f"{title}{datetime.now().timestamp()}".encode()).hexdigest()[:4]
    return f"{stamp}-{slugify(title, 40)}-{suffix}"


def write_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=False) + "\n")
    return path


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text())


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def which(name: str) -> str | None:
    return shutil.which(name)


def run(cmd: Sequence[str], timeout: int = 900, cwd: Path | None = None,
        env: dict[str, str] | None = None, capture: bool = True) -> subprocess.CompletedProcess:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        list(cmd),
        cwd=str(cwd or ROOT),
        timeout=timeout,
        capture_output=capture,
        text=True,
        env=merged,
    )


def check(cmd: Sequence[str], timeout: int = 900, cwd: Path | None = None) -> str:
    result = run(cmd, timeout=timeout, cwd=cwd)
    if result.returncode != 0:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(map(str, cmd))}\n"
            f"{(result.stderr or result.stdout or '')[-2000:]}"
        )
    return result.stdout


def ffprobe_json(path: Path) -> dict[str, Any]:
    out = check([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ], timeout=60)
    return json.loads(out)


def media_duration(path: Path) -> float:
    data = ffprobe_json(path)
    return float(data.get("format", {}).get("duration") or 0.0)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def human_time(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    if seconds < 60:
        return f"{seconds}s"
    return f"{seconds // 60}m {seconds % 60:02d}s"


def free_gb(path: Path = ROOT) -> float:
    usage = shutil.disk_usage(path)
    return usage.free / (1024 ** 3)


def available_ram_gb() -> float:
    """Roughly 'free + inactive + purgeable' on macOS."""
    try:
        out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
        page = int(subprocess.run(["sysctl", "-n", "hw.pagesize"], capture_output=True,
                                  text=True, timeout=5).stdout.strip() or 4096)
        fields: dict[str, int] = {}
        for line in out.splitlines()[1:]:
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            digits = re.sub(r"[^0-9]", "", value)
            if digits:
                fields[key.strip()] = int(digits)
        total = fields.get("Pages free", 0) + fields.get("Pages inactive", 0) + \
            fields.get("Pages purgeable", 0) + fields.get("Pages speculative", 0)
        return total * page / (1024 ** 3)
    except Exception:  # noqa: BLE001
        return 0.0


def on_battery() -> bool:
    try:
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
        return "Battery Power" in out
    except Exception:  # noqa: BLE001
        return False
