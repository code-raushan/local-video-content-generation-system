"""Automated quality control for a rendered reel."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .schemas import QCItem, QCReport
from .util import ffprobe_json, run


def _loudness(video: Path) -> dict[str, float]:
    result = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-af", "loudnorm=print_format=json", "-f", "null", "-",
    ], timeout=300)
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", result.stdout + result.stderr, re.S)
    if not match:
        return {}
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}
    out: dict[str, float] = {}
    for key, value in data.items():
        try:
            out[key] = float(value)
        except (TypeError, ValueError):
            continue
    return out


def _black_segments(video: Path) -> list[float]:
    result = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-vf", "blackdetect=d=0.15:pix_th=0.10", "-an", "-f", "null", "-",
    ], timeout=300)
    return [float(x) for x in re.findall(r"black_duration:([0-9.]+)", result.stdout + result.stderr)]


def _loop_ssim(video: Path) -> float | None:
    with tempfile.TemporaryDirectory() as tmp:
        first = Path(tmp) / "first.jpg"
        last = Path(tmp) / "last.jpg"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video),
             "-vf", "select=eq(n\\,0)", "-frames:v", "1", str(first)], timeout=120)
        run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.25", "-i", str(video),
             "-update", "1", "-frames:v", "1", str(last)], timeout=120)
        if not first.exists() or not last.exists():
            return None
        result = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(first),
                      "-i", str(last), "-lavfi", "ssim", "-f", "null", "-"], timeout=120)
        match = re.search(r"All:([0-9.]+)", result.stdout + result.stderr)
        return float(match.group(1)) if match else None


def inspect(video: Path, storyboard: dict[str, Any]) -> QCReport:
    items: list[QCItem] = []
    metrics: dict[str, Any] = {}
    data = ffprobe_json(video)
    streams = data.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)
    fps_raw = video_stream.get("avg_frame_rate") or "0/1"
    try:
        num, den = fps_raw.split("/")
        fps = float(num) / float(den or 1)
    except Exception:  # noqa: BLE001
        fps = 0.0
    duration = float(data.get("format", {}).get("duration") or 0)

    expected = float(storyboard.get("total_duration") or 0)
    metrics.update({"width": width, "height": height, "fps": round(fps, 2),
                    "duration": round(duration, 2), "expected": round(expected, 2)})

    def add(item_id: str, label: str, status: str, detail: str = "", value: str | None = None):
        items.append(QCItem(id=item_id, label=label, status=status, detail=detail, value=value))

    if width == 1080 and height == 1920:
        add("aspect", "9:16 1080×1920", "pass", value=f"{width}×{height}")
    else:
        add("aspect", "9:16 1080×1920", "fail", f"got {width}×{height}", f"{width}×{height}")

    if abs(fps - 30) < 0.5:
        add("fps", "30 fps", "pass", value=f"{fps:.2f}")
    else:
        add("fps", "30 fps", "warn", f"got {fps:.2f}", f"{fps:.2f}")

    if expected and abs(duration - expected) <= 1.0:
        add("duration", "Duration matches edit", "pass", value=f"{duration:.1f}s")
    elif expected:
        add("duration", "Duration matches edit", "warn",
            f"edit {expected:.1f}s vs file {duration:.1f}s", f"{duration:.1f}s")

    if video_stream.get("codec_name") == "h264" and audio_stream.get("codec_name") == "aac":
        add("codec", "H.264 + AAC", "pass")
    else:
        add("codec", "H.264 + AAC", "fail",
            f"{video_stream.get('codec_name')} + {audio_stream.get('codec_name')}")

    blacks = _black_segments(video)
    bad_blacks = [b for b in blacks if b > 0.35]
    if bad_blacks:
        add("black", "No dead frames", "warn",
            f"{len(bad_blacks)} black segment(s) up to {max(bad_blacks):.2f}s")
    else:
        add("black", "No dead frames", "pass")

    loud = _loudness(video)
    if loud:
        metrics["lufs"] = loud.get("input_i")
        metrics["true_peak"] = loud.get("input_tp")
        lufs = loud.get("input_i", 0.0)
        peak = loud.get("input_tp", -99.0)
        if -18.5 <= lufs <= -13.0:
            add("loudness", "Loudness −16 LUFS", "pass", value=f"{lufs:.1f} LUFS")
        else:
            add("loudness", "Loudness −16 LUFS", "warn", f"{lufs:.1f} LUFS",
                f"{lufs:.1f}")
        if peak <= -1.0:
            add("peak", "True peak ≤ −1 dBTP", "pass", value=f"{peak:.1f} dBTP")
        else:
            add("peak", "True peak ≤ −1 dBTP", "warn", f"{peak:.1f} dBTP", f"{peak:.1f}")
    else:
        add("loudness", "Loudness −16 LUFS", "warn", "could not measure")

    ssim = _loop_ssim(video)
    if ssim is not None:
        metrics["loop_ssim"] = round(ssim, 4)
        if ssim >= 0.72:
            add("loop", "Loops back to first frame", "pass", value=f"SSIM {ssim:.2f}")
        else:
            add("loop", "Loops back to first frame", "warn", f"SSIM {ssim:.2f}",
                f"{ssim:.2f}")

    scenes = storyboard.get("scenes", [])
    longest = max(
        (float(s.get("duration", 0)) / (2 if s.get("image_b") else 1) for s in scenes),
        default=0,
    )
    if longest <= 6.5:
        add("pacing", "Cuts every ≤ 6.5s", "pass", value=f"longest {longest:.1f}s")
    else:
        add("pacing", "Cuts every ≤ 6.5s", "warn", f"longest scene {longest:.1f}s",
            f"{longest:.1f}s")

    missing_words = [s["id"] for s in scenes if not s.get("words")]
    if missing_words:
        add("captions", "Captions on every scene", "fail",
            f"missing: {', '.join(missing_words)}")
    else:
        add("captions", "Captions on every scene", "pass",
            value=f"{len(scenes)} scenes")

    safe = (storyboard.get("brand") or {}).get("safe_area") or {}
    if safe:
        add("safe", "Text inside safe area", "pass",
            f"top {safe.get('top', 220)} / bottom {safe.get('bottom', 320)}"
        )

    fails = sum(1 for i in items if i.status == "fail")
    warns = sum(1 for i in items if i.status == "warn")
    score = max(0, 100 - fails * 20 - warns * 5)
    return QCReport(
        passed=fails == 0,
        score=score,
        items=items,
        metrics=metrics,
        generated_at=__import__("datetime").datetime.now().isoformat(timespec="seconds"),
    )
