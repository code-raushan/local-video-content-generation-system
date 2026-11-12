"""Stage assets for Remotion and render the composition."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from .config import RENDERER, ROOT, channel_palette, settings
from .util import check, which, write_json


def _public_dir(project_id: str) -> Path:
    path = RENDERER / "public" / "projects" / project_id
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def build_props(project: dict[str, Any], storyboard: dict[str, Any],
                channel: dict[str, Any], mix_wav: Path,
                loop_image: Path | None = None, props_suffix: str = "") -> dict[str, Any]:
    project_id = project["id"]
    public = _public_dir(project_id)
    source_dir = ROOT / "projects" / project["slug"]
    _ = source_dir

    scenes = []
    cursor = 0.0
    for index, scene in enumerate(storyboard["scenes"]):
        duration = round(float(scene["duration"]), 3)
        entry: dict[str, Any] = {
            "id": scene["id"],
            "index": index,
            "start": round(cursor, 3),
            "duration": duration,
            "narration": scene["narration"],
            "caption": scene["caption"],
            "beat": scene.get("beat", ""),
            "visualType": scene.get("visual_type", "still"),
            "transition": scene.get("transition", "fade"),
            "shotSize": scene.get("shot_size", "medium"),
            "cameraMove": scene.get("camera_move", "static"),
            "patternInterrupt": scene.get("pattern_interrupt", "none"),
            "chapter": scene.get("chapter", ""),
            "chapterTitle": scene.get("chapter_title", ""),
            "visualMode": scene.get("visual_mode", "archive"),
            "callouts": scene.get("callouts", []),
            "words": scene.get("words", []),
            "image": None,
            "imageB": None,
            "clip": None,
        }
        if scene.get("image"):
            src = ROOT / scene["image"]
            if src.exists():
                dest = public / "stills" / f"{scene['id']}{src.suffix}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                entry["image"] = f"projects/{project_id}/stills/{dest.name}"
        if scene.get("image_b"):
            src = ROOT / scene["image_b"]
            if src.exists():
                dest = public / "stills" / f"{scene['id']}_b{src.suffix}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                entry["imageB"] = f"projects/{project_id}/stills/{dest.name}"
        if scene.get("clip"):
            src = ROOT / scene["clip"]
            if src.exists():
                dest = public / "clips" / f"{scene['id']}{src.suffix}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                entry["clip"] = f"projects/{project_id}/clips/{dest.name}"
        scenes.append(entry)
        cursor += duration

    audio_dest = public / "audio" / "mix.wav"
    audio_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mix_wav, audio_dest)

    loop_prop = None
    if loop_image and loop_image.exists():
        loop_dest = public / "loop" / "frame.jpg"
        loop_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(loop_image, loop_dest)
        loop_prop = f"projects/{project_id}/loop/frame.jpg"

    brand = channel.get("brand") or {}
    props = {
        "width": storyboard.get("width", 1080),
        "height": storyboard.get("height", 1920),
        "fps": storyboard.get("fps", 30),
        "duration": round(cursor, 3),
        "title": storyboard.get("title", project["title"]),
        "hook": storyboard.get("hook") or project["title"],
        "handle": brand.get("handle") or f"@{channel['slug']}",
        "channel": channel.get("name", channel["slug"]),
        "palette": channel_palette(channel),
        "scenes": scenes,
        "loopImage": loop_prop,
        "safeArea": brand.get("safe_area") or {"top": 220, "bottom": 320},
        "captionMode": storyboard.get("caption_mode") or
                       (channel.get("content") or {}).get("caption_mode") or "clean",
        "mode": storyboard.get("mode") or "shorts",
        "audio": {"mix": f"projects/{project_id}/audio/mix.wav"},
    }
    write_json(RENDERER / "props" / f"{project_id}{props_suffix}.json", props)
    _ = source_dir
    return props


def render(project_id: str, props_path: Path, out: Path, frames: str | None = None,
           composition: str = "Reel", crf: int = 14) -> Path:
    binary = RENDERER / "node_modules" / ".bin" / "remotion"
    if not binary.exists():
        raise RuntimeError(
            "remotion is not installed — run `npm install` in renderer/ "
            "or use the procedural renderer"
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    concurrency = int(settings().get("render", {}).get("concurrency", 2))
    args = [
        str(binary), "render", "src/index.ts", composition, str(out),
        f"--props={props_path}",
        f"--concurrency={concurrency}",
        f"--crf={crf}",
    ]
    if frames:
        args.append(f"--frames={frames}")
    timeout = int(settings().get("render", {}).get("timeout_seconds", 3600))
    check(args, timeout=timeout, cwd=RENDERER)
    return out


def remotion_ready() -> bool:
    return (RENDERER / "node_modules" / ".bin" / "remotion").exists() and which("node") is not None
