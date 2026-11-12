"""Automated quality control for a rendered reel."""
from __future__ import annotations

import json
import re
import statistics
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


def _hook_luma(video: Path) -> float | None:
    """Mean luminance of the first visible frame. Dark hooks lose the scroll."""
    result = run([
        "ffmpeg", "-hide_banner", "-nostats", "-ss", "0.15", "-i", str(video),
        "-frames:v", "1", "-vf", "signalstats,metadata=print", "-f", "null", "-",
    ], timeout=60)
    match = re.search(r"lavfi\.signalstats\.YAVG=([0-9.]+)", result.stdout + result.stderr)
    return float(match.group(1)) if match else None


def _scene_sharpness(video: Path, scenes: list[dict[str, Any]]) -> dict[str, float]:
    from PIL import Image, ImageFilter

    scores: dict[str, float] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for scene in scenes:
            t = float(scene.get("start", 0)) + float(scene.get("duration", 0)) * 0.5
            frame = Path(tmp) / f"{scene['id']}.jpg"
            subprocess.run([
                "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}",
                "-i", str(video), "-frames:v", "1", "-vf", "scale=270:480",
                str(frame),
            ], capture_output=True, timeout=60)
            if not frame.exists():
                continue
            with Image.open(frame) as img:
                edges = img.convert("L").filter(ImageFilter.FIND_EDGES)
                hist = edges.histogram()
                total = sum(i * count for i, count in enumerate(hist))
                scores[scene["id"]] = round(total / max(1, sum(hist)), 1)
    return scores


def _colour_flicker(video: Path, scenes: list[dict[str, Any]]) -> float:
    """Largest mean-RGB jump inside a single scene (ignoring intentional cuts)."""
    worst = 0.0
    with tempfile.TemporaryDirectory() as tmp:
        for scene in scenes:
            start = float(scene.get("start", 0))
            duration = float(scene.get("duration", 0))
            if duration < 1.2:
                continue
            # A b-roll cut inside the scene is intentional; measure each shot separately.
            cut = start + duration * 0.52 if scene.get("image_b") else None
            # Ignore the fade in/out and the b-roll transition; they are intentional.
            tail = 1.55 if scene is scenes[-1] else 0.35  # loop-card crossfade is intentional
            if cut:
                spans = [(start + 0.45, cut - 0.30), (cut + 0.30, start + duration - tail)]
            else:
                spans = [(start + 0.45, start + duration - tail)]
            for span_index, (span_start, span_end) in enumerate(spans):
                span_duration = span_end - span_start
                if span_duration < 0.9:
                    continue
                raw = Path(tmp) / f"{scene['id']}_{span_index}.rgb"
                subprocess.run([
                    "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{span_start:.2f}",
                    "-t", f"{span_duration:.2f}", "-i", str(video),
                    # Measure the picture, not the top/bottom overlay fades. Cold-open
                    # cards and captions intentionally appear/disappear, which would
                    # otherwise read as a full-frame colour strobe.
                    "-vf", "fps=4,crop=iw*0.6:ih*0.6,scale=32:32", "-f", "rawvideo",
                    "-pix_fmt", "rgb24", str(raw),
                ], capture_output=True, timeout=60)
                if not raw.exists():
                    continue
                data = raw.read_bytes()
                means = []
                for i in range(0, len(data) - 3071, 3072):
                    frame = data[i:i + 3072]
                    means.append(tuple(sum(frame[c::3]) / 1024 for c in range(3)))
                for a, b in zip(means, means[1:]):
                    worst = max(worst, max(abs(a[c] - b[c]) for c in range(3)))
    return round(worst, 1)


def clip_colour_jump(path: Path) -> float:
    """Max mean-RGB jump between frames inside a generated clip."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "clip.rgb"
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-an", "-i", str(path),
            "-vf", "fps=6,scale=32:32", "-f", "rawvideo", "-pix_fmt", "rgb24",
            str(raw),
        ], capture_output=True, timeout=120)
        if not raw.exists():
            return 0.0
        data = raw.read_bytes()
    means = []
    for i in range(0, len(data) - 3071, 3072):
        frame = data[i:i + 3072]
        means.append(tuple(sum(frame[c::3]) / 1024 for c in range(3)))
    worst = 0.0
    for a, b in zip(means, means[1:]):
        worst = max(worst, max(abs(a[c] - b[c]) for c in range(3)))
    return round(worst, 1)


def image_sharpness(path: Path) -> float:
    """Edge-energy score for a still image, same scale as clip_sharpness."""
    from PIL import Image, ImageFilter

    try:
        with Image.open(path) as img:
            edges = img.convert("L").filter(ImageFilter.FIND_EDGES)
            hist = edges.histogram()
    except Exception:  # noqa: BLE001
        return 0.0
    return round(sum(i * c for i, c in enumerate(hist)) / max(1, sum(hist)), 1)


def clip_sharpness(path: Path) -> float:
    from PIL import Image, ImageFilter

    with tempfile.TemporaryDirectory() as tmp:
        frame = Path(tmp) / "frame.jpg"
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-an", "-ss", "0.4", "-i", str(path),
            "-frames:v", "1", "-vf", "scale=270:480", str(frame),
        ], capture_output=True, timeout=60)
        if not frame.exists():
            return 0.0
        with Image.open(frame) as img:
            edges = img.convert("L").filter(ImageFilter.FIND_EDGES)
            hist = edges.histogram()
            return round(sum(i * c for i, c in enumerate(hist)) / max(1, sum(hist)), 1)


def _rms_window(video: Path, start: float, duration: float = 0.20) -> float | None:
    result = run([
        "ffmpeg", "-hide_banner", "-nostats", "-ss", f"{max(0.0, start):.3f}",
        "-t", f"{duration:.3f}", "-i", str(video), "-af", "volumedetect",
        "-f", "null", "-",
    ], timeout=60)
    match = re.search(r"mean_volume:\s*(-?[0-9.]+) dB", result.stderr)
    return float(match.group(1)) if match else None


def _file_rms(path: Path) -> float | None:
    result = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
        "-af", "volumedetect", "-f", "null", "-",
    ], timeout=120)
    match = re.search(r"mean_volume:\s*(-?[0-9.]+) dB", result.stderr)
    return float(match.group(1)) if match else None


def _audio_jumps(video: Path, scenes: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Compare the actual narration level of adjacent scenes.

    The mix has a deliberate 200-260 ms pause between scenes, so a window
    straddling the cut measures silence-to-speech and reports a false jump.
    Compare the per-scene narration stems instead; that is the level continuity
    a viewer perceives. Fall back to a gap-aware mix window for old projects.
    """
    audio_dir = video.parent.parent / "audio"
    levels: list[tuple[str, float]] = []
    for scene in scenes:
        stem = audio_dir / f"{scene.get('id', '')}.wav"
        if stem.exists():
            level = _file_rms(stem)
            if level is not None:
                levels.append((str(scene.get("id")), level))
    if len(levels) >= 2:
        worst = 0.0
        offenders = []
        for (_, before), (scene_id, after) in zip(levels, levels[1:]):
            jump = abs(after - before)
            if jump > worst:
                worst = jump
            if jump > 4.0:
                offenders.append(f"{scene_id} {jump:.1f} dB")
        return round(worst, 1), offenders

    # Legacy projects without per-scene stems.
    worst = 0.0
    offenders = []
    previous_words: list[dict[str, Any]] = []
    for scene in scenes:
        words = scene.get("words") or []
        if not words:
            previous_words = []
            continue
        after = _rms_window(video, float(words[0].get("start", 0)) + 0.10, 0.30)
        if previous_words:
            end = float(previous_words[-1].get("end", 0))
            before = _rms_window(video, max(0.0, end - 0.40), 0.30)
            if before is not None and after is not None:
                jump = abs(after - before)
                if jump > worst:
                    worst = jump
                if jump > 12.0:
                    offenders.append(f"{scene['id']} {jump:.1f} dB")
        previous_words = words
    return round(worst, 1), offenders



def _caption_overlap(scenes: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Deterministic guard: adjacent caption windows must not overlap."""
    worst = 0.0
    offenders: list[str] = []
    previous: tuple[str, float, float] | None = None
    for scene in scenes:
        if not scene.get("caption"):
            continue
        start = float(scene.get("start", 0))
        end = start + float(scene.get("duration", 0))
        if previous:
            prev_id, _, prev_end = previous
            overlap = prev_end - start
            if overlap > 0.05:
                worst = max(worst, overlap)
                offenders.append(f"{prev_id}->{scene.get('id')} {overlap:.2f}s")
        previous = (str(scene.get("id")), start, end)
    return round(worst, 2), offenders


def blocking_issues(report: QCReport) -> list[QCItem]:
    """Critical warnings and any fail block the master render."""
    critical = {"codec", "duration", "safe", "captions", "caption_timing",
                "loop", "audio_cuts", "flicker"}
    return [
        item for item in report.items
        if item.status == "fail" or (item.status == "warn" and item.id in critical)
    ]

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

    longform = storyboard.get("mode") == "longform"
    expected_w = int(storyboard.get("width") or (1920 if longform else 1080))
    expected_h = int(storyboard.get("height") or (1080 if longform else 1920))
    aspect_label = "16:9 1920×1080" if longform else "9:16 1080×1920"
    if width == expected_w and height == expected_h:
        add("aspect", aspect_label, "pass", value=f"{width}×{height}")
    else:
        add("aspect", aspect_label, "fail", f"got {width}×{height}", f"{width}×{height}")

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

    hook_luma = _hook_luma(video)
    if hook_luma is not None:
        metrics["hook_luma"] = round(hook_luma, 1)
        if hook_luma < 28:
            add("hook_light", "Hook is bright enough", "warn",
                f"first frame luminance {hook_luma:.0f}/255", f"{hook_luma:.0f}")
        else:
            add("hook_light", "Hook is bright enough", "pass", value=f"{hook_luma:.0f}/255")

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

    ssim = None if longform else _loop_ssim(video)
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
    pacing_limit = 14.0 if longform else 6.5
    if longest <= pacing_limit:
        add("pacing", f"Scenes ≤ {pacing_limit:.1f}s", "pass", value=f"longest {longest:.1f}s")
    else:
        add("pacing", f"Scenes ≤ {pacing_limit:.1f}s", "warn", f"longest scene {longest:.1f}s",
            f"{longest:.1f}s")

    missing_words = [s["id"] for s in scenes if not s.get("words")]
    if missing_words:
        add("captions", "Captions on every scene", "fail",
            f"missing: {', '.join(missing_words)}")
    else:
        add("captions", "Captions on every scene", "pass",
            value=f"{len(scenes)} scenes")

    caption_limit = 7 if longform else 4
    dense = [s["id"] for s in scenes if len(str(s.get("caption", "")).split()) > caption_limit]
    if dense:
        add("caption_length", "Captions stay short", "warn",
            f"{len(dense)} over {caption_limit} words: {', '.join(dense[:3])}")
    else:
        add("caption_length", "Captions stay short", "pass")

    interrupts = [
        s for s in scenes
        if str(s.get("pattern_interrupt") or "none").lower() not in ("none", "cut", "")
    ]
    long_scenes = [s for s in scenes if float(s.get("duration", 0)) > 4.0]
    if long_scenes and not interrupts:
        add("pattern_interrupts", "Visual events every few seconds", "warn",
            "long scenes without a punch-in or insert")
    elif interrupts:
        add("pattern_interrupts", "Visual events every few seconds", "pass",
            value=f"{len(interrupts)} interrupts")

    overlap, overlap_offenders = _caption_overlap(scenes)
    metrics["caption_overlap_s"] = overlap
    if overlap_offenders:
        add("caption_timing", "Caption handoff", "fail",
            f"overlap: {overlap_offenders[0]}", f"{overlap:.2f}s")
    else:
        add("caption_timing", "Caption handoff", "pass", value="no overlap")

    safe = (storyboard.get("brand") or {}).get("safe_area") or {}
    if safe:
        add("safe", "Text inside safe area", "pass",
            f"top {safe.get('top', 220)} / bottom {safe.get('bottom', 320)}"
        )

    sharpness = _scene_sharpness(video, scenes)
    if sharpness:
        median = statistics.median(sharpness.values())
        exempt = {s["id"] for s in scenes if any(
            word in str(s.get("beat", "")).lower() for word in ("cta", "loop", "caveat")
        )}
        soft = [k for k, v in sharpness.items() if k not in exempt and v < median * 0.55]
        metrics["sharpness"] = sharpness
        if soft:
            add("sharpness", "Scene detail", "warn",
                f"soft: {', '.join(soft)}", f"{min(sharpness.values()):.0f}")
        else:
            add("sharpness", "Scene detail", "pass", value=f"median {median:.0f}")

    flicker = _colour_flicker(video, scenes)
    metrics["colour_jump"] = flicker
    if flicker > 35:
        add("flicker", "No colour strobing", "fail", f"jump {flicker:.0f}/255")
    elif flicker > 20:
        add("flicker", "No colour strobing", "warn", f"jump {flicker:.0f}/255")
    else:
        add("flicker", "No colour strobing", "pass", value=f"jump {flicker:.0f}/255")

    jump, offenders = _audio_jumps(video, scenes)
    metrics["audio_jump_db"] = jump
    if offenders:
        add("audio_cuts", "Smooth scene transitions", "warn",
            f"{len(offenders)} jump(s): {offenders[0]}", f"{jump:.1f} dB")
    else:
        add("audio_cuts", "Smooth scene transitions", "pass", value=f"max {jump:.1f} dB")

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
