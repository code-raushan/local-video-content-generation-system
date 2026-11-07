"""Render the top hook variants as cheap 3-second test clips."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import db, local_models, render, voice
from .config import ROOT, load_channel, project_dir, rel
from .util import read_json


def _synth(text: str, path: Path, channel: dict[str, Any]) -> None:
    cfg = channel.get("voice") or {}
    backend = str(cfg.get("backend") or "say").lower()
    path.parent.mkdir(parents=True, exist_ok=True)
    if backend in ("kokoro", "mlx", "mlx_audio") and local_models.status().get("kokoro"):
        try:
            local_models.kokoro_tts(text, path, cfg)
            return
        except Exception:  # noqa: BLE001
            pass
    voice.synth_scene(text, path, cfg)


def render_variants(project_id: str, limit: int = 3) -> dict[str, Any]:
    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    if not project:
        raise KeyError(project_id)
    directory = project_dir(project)
    plan = read_json(directory / "content_plan.json") or {}
    storyboard = read_json(directory / "storyboard.json") or {}
    hooks = plan.get("hooks") or []
    scenes = storyboard.get("scenes") or []
    if not hooks:
        raise ValueError("no hook variants yet; run the script stage first")
    if not scenes or not scenes[0].get("image"):
        raise ValueError("keyframes are not ready; approve Gate A first")

    channel = load_channel(project["channel"])
    first = scenes[0]
    out_dir = directory / "hooks"
    out_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []

    for index, hook in enumerate(hooks[:max(1, min(limit, 5))], start=1):
        spoken = str(hook.get("spoken") or hook.get("text") or "").strip()
        if not spoken:
            continue
        wav = out_dir / f"hook_{index}.wav"
        video = out_dir / f"hook_{index}.mp4"
        _synth(spoken, wav, channel)

        preview = {
            "title": project["title"],
            "hook": str(hook.get("text") or spoken),
            "channel": project["channel"],
            "template": project["template"],
            "width": storyboard.get("width", 1080),
            "height": storyboard.get("height", 1920),
            "fps": storyboard.get("fps", 30),
            "total_duration": 3.0,
            "hero_safe": storyboard.get("hero_safe", False),
            "caption_mode": "clean",
            "scenes": [{
                "id": f"hook_{index}",
                "index": 0,
                "start": 0,
                "duration": 3.0,
                "narration": spoken,
                "caption": "",
                "beat": "hook",
                "visual_type": "still",
                "image_prompt": "",
                "video_prompt": "",
                "video_subject": "",
                "motion_prompt": "slow push in",
                "transition": "zoom",
                "shot_size": "wide",
                "camera_move": "push_in",
                "purpose": "hook",
                "pattern_interrupt": "none",
                "words": [],
                "image": first["image"],
                "image_b": None,
                "clip": None,
                "thumb": first.get("thumb"),
            }],
            "audio": {},
            "brand": storyboard.get("brand") or {},
            "generated_by": "hook-lab",
        }
        props = render.build_props(
            project, preview, channel, wav,
            props_suffix=f"_hook_{index}",
        )
        props_path = ROOT / "renderer" / "props" / f"{project_id}_hook_{index}.json"
        # build_props writes the same path; read it back only to keep the API shape stable.
        _ = props
        render.render(project_id, props_path, video, frames="0-89")

        db.execute(
            """INSERT INTO artifacts(project_id, stage, scene_id, kind, path, meta_json, created_at)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(project_id, stage, scene_id, kind) DO UPDATE SET
                 path=excluded.path, meta_json=excluded.meta_json, created_at=excluded.created_at""",
            (project_id, "script", f"hook_{index}", "hook_variant", rel(video),
             json.dumps({"score": hook.get("score"), "type": hook.get("type")}, sort_keys=True),
             db.now()),
        )
        results.append({
            "id": f"hook_{index}",
            "text": hook.get("text"),
            "spoken": spoken,
            "score": hook.get("score"),
            "type": hook.get("type"),
            "video": rel(video),
            "wav": rel(wav),
        })

    (directory / "hook_variants.json").write_text(json.dumps(results, indent=2, sort_keys=True))
    return {"ok": True, "variants": results}
