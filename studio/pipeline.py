"""Pipeline stages, durable runner, approvals and revision."""
from __future__ import annotations

import json
import os
import queue
from datetime import datetime
import re
import statistics
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from . import align, art, audio, db, local_models, notify, qc, render, research, review, voice, writer
from .config import (
    PROJECTS,
    ROOT,
    abs_path,
    channel_palette,
    load_channel,
    project_dir,
    rel,
    settings,
)
from .schemas import Brief, ContentPlan, QCReport, Script, Storyboard
from .util import (
    available_ram_gb,
    check,
    free_gb,
    human_time,
    media_duration,
    new_project_id,
    read_json,
    write_json,
)

STAGES: list[tuple[str, str]] = [
    ("research", "Research"),
    ("script", "Script"),
    ("voice", "Narration"),
    ("align", "Timing"),
    ("storyboard", "Storyboard"),
    ("stills", "Keyframes"),
    ("gate_a", "Gate A · Review"),
    ("motion", "Motion"),
    ("music", "Music"),
    ("sfx", "Sound design"),
    ("assemble", "Edit"),
    ("qc", "Quality check"),
    ("review", "AI review"),
    ("gate_b", "Gate B · Review"),
    ("master", "Master"),
]
STAGE_ORDER = {name: i for i, (name, _) in enumerate(STAGES)}
STAGE_LABELS = dict(STAGES)
GATES = {"gate_a": "a", "gate_b": "b"}

HEAVY = {"mflux", "ltx", "acestep", "mlx"}

# A hero clip is only as good as the still it is conditioned on. LTX I2V preserves
# architecture and landscapes well, but warps hands, faces and crowds. `--hero-safe`
# keeps the hero shot in the first category.
_UNSAFE_HERO = re.compile(
    r"\b(hands?|fingers?|people|persons?|faces?|portraits?|men|women|man|woman|"
    r"child|children|crowd|workers?|executives?|traders?|figures?|silhouettes?)\b",
    re.I,
)
_NEGATED_HERO = re.compile(
    r"\b(?:no|without|zero)\s+(?:people|persons?|hands?|faces?|crowds?|figures?|"
    r"silhouettes?|workers?|executives?|traders?|children?|child|men|women|man|woman)\b",
    re.I,
)
_CLOSEUP = re.compile(r"\b(close[- ]?up|macro|extreme close|detail shot)\b", re.I)
_WIDE_HERO = re.compile(
    r"\b(wide|aerial|landscape|architecture|architectural|building|skyline|facade|"
    r"hall|corridor|aisle|substation|power plant|solar|desert|city|street|highway|"
    r"bridge|tower|warehouse|factory|data cent(?:er|re)|server room|control room|"
    r"trading floor|lobby|terminal|port|rooftop|industrial)\b",
    re.I,
)


def _hero_safe_visual(text: str) -> bool:
    """True when a visual prompt is a wide architectural/landscape shot."""
    cleaned = _NEGATED_HERO.sub("", text or "")
    return bool(
        cleaned
        and _WIDE_HERO.search(cleaned)
        and not _CLOSEUP.search(cleaned)
        and not _UNSAFE_HERO.search(cleaned)
    )


def _safe_hero_motifs(channel: dict[str, Any]) -> list[str]:
    brand = channel.get("brand") or {}
    candidates = brand.get("hero_motifs") or brand.get("video_motifs") or []
    safe = [m for m in candidates if _hero_safe_visual(m)]
    return safe or candidates or [
        "wide architectural establishing shot at dusk, empty scene, no people"
    ]


# --------------------------------------------------------------------------- context

class Ctx:
    def __init__(self, project: dict[str, Any], stage: str, job_id: int):
        self.project = project
        self.stage = stage
        self.job_id = job_id
        self.channel = load_channel(project["channel"])
        self.options = db.loads(project.get("options_json"), {})
        self.dir = project_dir(project)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._last = 0.0

    def log(self, message: str, level: str = "info") -> None:
        db.add_event(self.project["id"], self.stage, message, level)

    def report(self, progress: float, message: str = "", force: bool = False) -> None:
        now = time.time()
        if not force and now - self._last < 0.35:
            return
        self._last = now
        db.execute(
            "UPDATE jobs SET progress=?, message=? WHERE id=?",
            (float(progress), message[:300], self.job_id),
        )
        if message:
            self.log(message)

    def artifact(self, kind: str, path: Path, scene_id: str | None = None,
                 meta: dict[str, Any] | None = None) -> str:
        relative = rel(path)
        db.execute(
            """INSERT INTO artifacts(project_id, stage, scene_id, kind, path, meta_json, created_at)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(project_id, stage, scene_id, kind) DO UPDATE SET
                 path=excluded.path, meta_json=excluded.meta_json, created_at=excluded.created_at""",
            (self.project["id"], self.stage, scene_id, kind, relative,
             db.dumps(meta or {}), db.now()),
        )
        return relative

    def data(self, name: str) -> Any:
        return read_json(self.dir / name)

    def write(self, name: str, data: Any) -> Path:
        return write_json(self.dir / name, data)

    @property
    def template(self) -> dict[str, Any]:
        templates = self.channel.get("templates") or {}
        name = self.project["template"]
        return templates.get(name) or next(iter(templates.values()), {"id": "contrarian"})


# --------------------------------------------------------------------------- stages

_IMAGE_TEXT_WORDS = re.compile(
    r"\b(labeled|labelled|labels?|lettering|typography|signage|captions?|subtitles?|"
    r"text|words|writing|ui|user interface)\b",
    re.I,
)


def _image_prompt_clean(prompt: str) -> str:
    text = prompt or ""
    # Drop whole negative text/label clauses first so stripping the words does
    # not leave fragments like "no people,., no logos".
    text = re.sub(
        r"\b(?:no|without|free of)\s+(?:any\s+|readable\s+|visible\s+)?"
        r"(?:text|labels?|lettering|typography|signage|captions?|subtitles?|logos?|watermarks?)\b",
        "",
        text,
        flags=re.I,
    )
    text = _IMAGE_TEXT_WORDS.sub("", text)
    text = re.sub(r"\b(?:no|without|free of)\s+(?:readable\s+|visible\s+|any\s+)?(?=[,.;]|$)",
                  "", text, flags=re.I)
    text = re.sub(r"\b(?:or|and)\s*(?=[,.;]|$)", "", text, flags=re.I)
    text = re.sub(r",\s*([.;])", r"\1", text)
    text = re.sub(r"\.\s*,", ".", text)
    text = re.sub(r"\s*,\s*,+", ",", text)
    text = re.sub(r"\s+([,.;])", r"\1", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" ,.")
    return (text + ". Unlabelled surfaces, blank panels, no lettering, no labels, "
            "no text, no logos, no watermarks.").strip()


def _longform(ctx: Ctx) -> bool:
    return (
        str(ctx.template.get("mode") or "").lower() == "longform"
        or str((ctx.channel.get("content") or {}).get("mode") or "").lower() == "longform"
    )


def stage_research(ctx: Ctx) -> None:
    ctx.report(0.05, "Gathering sources")
    brief = research.gather(ctx.project["idea"], ctx.channel)
    ctx.write("brief.json", brief.model_dump())
    ctx.artifact("brief", ctx.dir / "brief.json")
    note = "verified with sources" if brief.verified else "unverified — staying qualitative"
    ctx.report(1.0, f"Brief ready · {note}", force=True)


def stage_script(ctx: Ctx) -> None:
    ctx.report(0.05, "Planning the story")
    brief = Brief.model_validate(ctx.data("brief.json"))

    if _longform(ctx):
        from . import longform

        ctx.report(0.15, "Drafting documentary chapters")
        script = longform.write_longform(brief, ctx.channel, ctx.template, ctx.options)
        plan = longform.plan_from_script(script, brief, ctx.channel)
        content_score = longform.score_longform(script, plan, brief)
    else:
        plan = writer.plan_content(brief, ctx.channel, ctx.template, ctx.options)
        ctx.report(0.25, "Drafting script")
        script = writer.write_script(brief, ctx.channel, ctx.template, ctx.options, plan=plan)
        ctx.report(0.75, "Scoring content")
        content_score = writer.score_content(script, plan, brief, ctx.channel, ctx.options)

    ctx.write("content_plan.json", plan.model_dump())
    ctx.artifact("content_plan", ctx.dir / "content_plan.json")
    ctx.write("script.json", script.model_dump())
    ctx.artifact("script", ctx.dir / "script.json")
    ctx.write("content_score.json", content_score.model_dump())
    ctx.artifact("content_score", ctx.dir / "content_score.json")

    db.execute(
        "UPDATE projects SET title=?, updated_at=? WHERE id=?",
        (script.title[:120], db.now(), ctx.project["id"]),
    )
    ctx.report(
        1.0,
        f"{len(script.scenes)} scenes · hook {script.hook_score}/5 · content {content_score.total}/100",
        force=True,
    )


def stage_voice(ctx: Ctx) -> None:
    script = Script.model_validate(ctx.data("script.json"))
    voice_cfg = ctx.channel.get("voice") or {}
    scene_dir = ctx.dir / "audio"
    scene_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for i, scene in enumerate(script.scenes):
        ctx.report((i + 0.2) / len(script.scenes), f"Speaking scene {i + 1}/{len(script.scenes)}")
        path = scene_dir / f"{scene.id}.wav"
        backend = (voice_cfg.get("backend") or "say").lower()
        try:
            if backend in ("kokoro", "mlx", "mlx_audio"):
                local_models.kokoro_tts(scene.narration, path, voice_cfg)
            else:
                voice.synth_scene(scene.narration, path, voice_cfg)
        except Exception as exc:  # noqa: BLE001
            if (voice_cfg.get("fallback_backend") or "").lower() == "say":
                ctx.log(f"Kokoro failed, using macOS voice: {exc}", "warn")
                voice.synth_scene(scene.narration, path, voice_cfg)
            else:
                raise
        paths.append(path)
        ctx.artifact("scene_voice", path, scene_id=scene.id)
    ctx.report(0.9, "Joining narration")
    narration = scene_dir / "narration.wav"
    spans = voice.concat_scenes(paths, float(voice_cfg.get("gap", 0.18)), narration)
    write_json(scene_dir / "spans.json", spans)
    ctx.artifact("narration", narration)
    total = spans[-1][1] if spans else 0
    ctx.report(1.0, f"Narration {human_time(total)}", force=True)


def stage_align(ctx: Ctx) -> None:
    script = Script.model_validate(ctx.data("script.json"))
    spans = [tuple(x) for x in ctx.data("audio/spans.json")]
    backend = settings()["backends"].get("align", "heuristic")
    word_sets: list[list[dict[str, Any]]] = []

    if backend == "whisper" and local_models.status().get("whisper"):
        ctx.report(0.2, "Aligning with Whisper")
        try:
            words = local_models.whisper_words(
                ctx.dir / "audio/narration.wav", ctx.dir / "audio/words.json"
            )
            for scene, (start, end) in zip(script.scenes, spans):
                scene_words = [
                    w for w in words
                    if (start - 0.18) <= float(w.get("start", 0)) < (end + 0.02)
                ]
                if not scene_words:
                    scene_words = align.align_scene(
                        align.tokenize(scene.narration), start, end
                    )
                word_sets.append(scene_words)
        except Exception as exc:  # noqa: BLE001
            ctx.log(f"Whisper failed, using heuristic timing: {exc}", "warn")
            word_sets = align.align_all([s.model_dump() for s in script.scenes], spans)
    else:
        word_sets = align.align_all([s.model_dump() for s in script.scenes], spans)

    ctx.write("align.json", word_sets)
    ctx.artifact("align", ctx.dir / "align.json")
    count = sum(len(x) for x in word_sets)
    ctx.report(1.0, f"{count} words timed · {backend}", force=True)


def stage_storyboard(ctx: Ctx) -> None:
    script = Script.model_validate(ctx.data("script.json"))
    spans = [tuple(x) for x in ctx.data("audio/spans.json")]
    words = ctx.data("align.json") or []
    brand = ctx.channel.get("brand") or {}
    video_motifs = brand.get("video_motifs") or []
    motion_backend = settings()["backends"].get("motion", "none")
    hero_safe = bool(ctx.options.get("hero_safe"))
    safe_hero_motifs = _safe_hero_motifs(ctx.channel) if hero_safe else []
    longform = _longform(ctx)
    caption_mode = (
        "documentary" if longform else
        (ctx.channel.get("content") or {}).get("caption_mode")
        or ctx.template.get("caption_mode")
        or "clean"
    )
    width = 1920 if longform else settings()["render"]["width"]
    height = 1080 if longform else settings()["render"]["height"]
    try:
        content_plan = ContentPlan.model_validate(ctx.data("content_plan.json") or {})
    except Exception:  # noqa: BLE001
        content_plan = None
    shot_plan = list(content_plan.shots) if content_plan else []

    scenes = []
    previous_shot_size = ""
    default_heroes = int(
        ctx.options.get("hero_shots", (ctx.channel.get("defaults") or {}).get("hero_shots", 1))
    )
    hero_budget = default_heroes if motion_backend != "none" else 0
    hero_indices = set()
    if hero_budget >= 2:
        hero_indices = {0, max(1, len(script.scenes) - 3)}
    elif hero_budget == 1:
        hero_indices = {0}
    for i, (scene, (start, end)) in enumerate(zip(script.scenes, spans)):
        next_start = spans[i + 1][0] if i + 1 < len(spans) else end
        duration = max(1.6, next_start - start)
        visual_type = "ai_video" if i in hero_indices else "still"
        transition = "zoom" if visual_type == "ai_video" or i == 0 else "fade"
        if ctx.template.get("cut_style") == "hard" or longform:
            transition = "cut" if i else "fade"

        planned = shot_plan[i] if i < len(shot_plan) else None
        shot_size = (planned.shot_size if planned else "medium").lower()
        if shot_size == previous_shot_size:
            shot_size = "wide" if shot_size != "wide" else "medium"
        previous_shot_size = shot_size
        camera_move = (planned.camera_move if planned else "static").lower()
        pattern_interrupt = (planned.pattern_interrupt if planned else "none").lower()
        shot_purpose = (planned.purpose if planned else scene.beat) or scene.beat

        # Hero-safe reels keep the approved still in wide architecture/landscape
        # territory: no people, hands, faces, or macro body-part shots. If the
        # writer chose a close-up, swap in a channel hero motif for this scene.
        visual = scene.visual
        image_prompt = art.prompt_for(
            {"visual": visual},
            brand.get("visual_style", "cinematic editorial photography"),
        )
        if planned and planned.subject and not (hero_safe and i in hero_indices):
            image_prompt = art.prompt_for(
                {"visual": f"{visual}. Shot direction: {planned.subject}"},
                brand.get("visual_style", "cinematic editorial photography"),
            )
        if longform and str(ctx.template.get("longform_style")) == "atlas_system":
            image_prompt += (
                " Technical cutaway or exploded-view composition, clean structural detail, "
                "unlabelled surfaces, blank panels, no lettering, no labels, no people."
            )
        elif longform and str(ctx.template.get("longform_style")) == "atlas_idea":
            image_prompt += (
                " Clean editorial diagram or visualization background, high contrast, "
                "clear geometry, no readable text, no logos, no people."
            )
        video_motif = video_motifs[i % len(video_motifs)] if video_motifs else ""
        if hero_safe and i in hero_indices:
            if not _hero_safe_visual(visual):
                visual = safe_hero_motifs[i % len(safe_hero_motifs)]
                image_prompt = art.prompt_for(
                    {"visual": visual},
                    brand.get("visual_style", "cinematic editorial photography"),
                )
            image_prompt += " Empty scene, no people, no hands, no faces."
            video_motif = visual
        video_prompt = (
            f"{video_motif}. "
            + ("Wide architectural or landscape establishing shot. " if hero_safe else "")
            + "Empty scene, no people, no hands, no faces, no text, no logos. "
            "Slow dolly forward, stable exposure, cinematic film grain."
        ) if (visual_type == "ai_video" and video_motif) else ""

        image_prompt = _image_prompt_clean(image_prompt)
        scenes.append({
            "id": scene.id,
            "index": i,
            "start": round(start, 3),
            "duration": round(duration, 3),
            "narration": scene.narration,
            "caption": scene.caption,
            "beat": scene.beat,
            "visual_type": visual_type,
            "image_prompt": image_prompt,
            "video_prompt": video_prompt,
            "video_subject": video_motif or visual,
            "motion_prompt": scene.motion_prompt,
            "transition": transition,
            "shot_size": shot_size,
            "camera_move": camera_move,
            "purpose": shot_purpose,
            "pattern_interrupt": "chapter_card" if longform and i and scene.chapter != script.scenes[i - 1].chapter else pattern_interrupt,
            "chapter": scene.chapter,
            "chapter_title": scene.chapter_title,
            "visual_mode": scene.visual_mode,
            "callouts": scene.callouts,
            "words": words[i] if i < len(words) else [],
            "image": None,
            "image_b": None,
            "clip": None,
        })

    storyboard = {
        "title": script.title,
        "hook": script.hook,
        "channel": ctx.project["channel"],
        "template": ctx.project["template"],
        "width": width,
        "height": height,
        "fps": settings()["render"]["fps"],
        "total_duration": round(scenes[-1]["start"] + scenes[-1]["duration"], 3),
        "hero_safe": hero_safe,
        "caption_mode": caption_mode,
        "mode": "longform" if longform else "shorts",
        "scenes": scenes,
        "audio": {
            "narration": rel(ctx.dir / "audio/narration.wav"),
            "music": rel(ctx.dir / "audio/music.wav"),
            "sfx": rel(ctx.dir / "audio/sfx.wav"),
        },
        "brand": {
            "safe_area": brand.get("safe_area") or ({"top": 80, "bottom": 120} if longform else {"top": 220, "bottom": 320}),
            "palette": channel_palette(ctx.channel),
        },
        "generated_by": script.generated_by,
    }
    Storyboard.model_validate(storyboard)
    ctx.write("storyboard.json", storyboard)

    n = (db.scalar("SELECT MAX(n) FROM versions WHERE project_id=?", (ctx.project["id"],)) or 0) + 1
    db.execute(
        """INSERT INTO versions(project_id, n, script_json, storyboard_json, note, created_at)
           VALUES(?,?,?,?,?,?)""",
        (ctx.project["id"], n, db.dumps(script.model_dump()), db.dumps(storyboard),
         ctx.options.get("feedback", ""), db.now()),
    )
    ctx.artifact("storyboard", ctx.dir / "storyboard.json")
    ctx.report(1.0, f"{len(scenes)} scenes · {human_time(storyboard['total_duration'])}", force=True)


def stage_stills(ctx: Ctx) -> None:
    storyboard = Storyboard.model_validate(ctx.data("storyboard.json"))
    palette = channel_palette(ctx.channel)
    still_dir = ctx.dir / "stills"
    thumb_dir = ctx.dir / "thumbs"
    still_dir.mkdir(parents=True, exist_ok=True)
    thumb_dir.mkdir(parents=True, exist_ok=True)
    backend = settings()["backends"].get("stills", "procedural")
    image_steps = int(ctx.template.get("image_steps") or settings().get("images", {}).get("steps", 8))
    image_guidance = settings().get("images", {}).get("guidance", 3.5)
    longform = storyboard.mode == "longform"
    dense_longform = str(ctx.template.get("longform_style")) in ("atlas_system", "atlas_idea")
    chapter_images: dict[tuple[str, int], Path] = {}
    chapter_seen: dict[str, int] = {}
    regen = ctx.options.get("regen_scenes") or []
    seed_bump = 7919 if regen else 0
    sharp_scores: list[tuple[float, int, Any, Path]] = []
    if backend in HEAVY:
        _memory_gate(ctx)
    for i, scene in enumerate(storyboard.scenes):
        ctx.report(i / max(1, len(storyboard.scenes)), f"Keyframe {i + 1}/{len(storyboard.scenes)}")
        path = still_dir / f"{scene.id}.jpg"
        thumb = thumb_dir / f"{scene.id}.jpg"
        existing = db.one(
            "SELECT path FROM artifacts WHERE project_id=? AND stage='stills' AND scene_id=?",
            (ctx.project["id"], scene.id),
        )
        forced = scene.id in regen
        if forced:
            scene.image = None
            scene.image_b = None
            scene.thumb = None
        if (
            not forced
            and existing
            and (ROOT / existing["path"]).exists()
            and not ctx.options.get("regen_stills")
        ):
            scene.image = existing["path"]
            scene.thumb = rel(thumb) if thumb.exists() else None
            sharp_scores.append((qc.image_sharpness(ROOT / existing["path"]), i, scene, ROOT / existing["path"]))
            continue

        chapter_index = chapter_seen.get(scene.chapter, 0)
        chapter_seen[scene.chapter] = chapter_index + 1
        image_slot = chapter_index // 2 if dense_longform else 0
        image_key = (scene.chapter, image_slot)
        if longform and image_key in chapter_images and not forced:
            cached = chapter_images[image_key]
            scene.image = rel(cached)
            thumb = thumb_dir / f"{scene.id}.jpg"
            art.render_thumb(thumb, cached, width=480, height=270)
            scene.thumb = rel(thumb)
            ctx.artifact("still", cached, scene_id=scene.id, meta={"backend": backend, "reused": True})
            continue

        if backend == "mflux":
            raw = still_dir / f"{scene.id}_raw.jpg"
            meta = local_models.flux_image(
                scene.image_prompt, raw,
                width=1600 if longform else 896, height=896 if longform else 1600,
                seed=1000 + i * 37 + sum(ord(c) for c in storyboard.title[:20]) + seed_bump,
                steps=image_steps,
                guidance=image_guidance,
                negative_prompt=local_models.NEGATIVE_IMAGE_PROMPT,
            )
            _upscale(raw, path, storyboard.width, storyboard.height)
            raw.unlink(missing_ok=True)
            ctx.log(f"{scene.id} · FLUX {meta['seconds']}s")
        else:
            art.render_still(
                path,
                prompt=scene.image_prompt,
                palette=palette,
                seed=1000 + i * 37 + sum(ord(c) for c in storyboard.title[:20]),
                width=1920 if longform else 1080,
                height=1080 if longform else 1920,
            )
        art.render_thumb(thumb, path, width=480 if longform else 270, height=270 if longform else 480)
        if longform:
            chapter_images[image_key] = path
        scene.image = rel(path)
        scene.thumb = rel(thumb)
        ctx.artifact("still", path, scene_id=scene.id, meta={"backend": backend})
        sharp_scores.append((qc.image_sharpness(path), i, scene, path))

        # Long scenes get a second visual so the cut rate stays high.
        if scene.duration >= 6.2 and not longform:
            alt = still_dir / f"{scene.id}_b.jpg"
            if backend == "mflux":
                alt_prompt = scene.image_prompt.replace(
                    "No text, no logos, no watermarks.",
                    "Alternate angle, wider framing, same palette and lighting. "
                    "No text, no logos, no watermarks.",
                )
                raw_alt = still_dir / f"{scene.id}_b_raw.jpg"
                meta = local_models.flux_image(
                    _image_prompt_clean(alt_prompt), raw_alt,
                    width=896, height=1600,
                    seed=2000 + i * 53 + sum(ord(c) for c in storyboard.title[:20]) + seed_bump,
                    steps=image_steps,
                    guidance=image_guidance,
                    negative_prompt=local_models.NEGATIVE_IMAGE_PROMPT,
                )
                _upscale(raw_alt, alt, storyboard.width, storyboard.height)
                raw_alt.unlink(missing_ok=True)
                ctx.log(f"{scene.id} b-roll · FLUX {meta['seconds']}s")
            else:
                art.render_still(
                    alt, prompt=scene.image_prompt + " alternate angle",
                    palette=palette, seed=2000 + i * 53,
                )
            scene.image_b = rel(alt)
            ctx.artifact("still_b", alt, scene_id=scene.id, meta={"backend": backend})

    # Phase 7: automatically repair the softest stills instead of leaving the
    # fix to a manual `still:<id>` revision. Max two repairs per pass.
    if backend == "mflux" and len(sharp_scores) >= 3:
        median = statistics.median(score for score, *_ in sharp_scores)
        threshold = max(2.5, median * 0.65)
        candidates = [
            item for item in sorted(sharp_scores, key=lambda row: row[0])
            if item[0] < threshold
            and not any(word in str(item[2].beat).lower() for word in ("cta", "loop", "caveat"))
        ][:2]
        if candidates:
            ctx.log(f"soft stills · repairing {len(candidates)} below {threshold:.1f}")
        for score, i, scene, path in candidates:
            ctx.report(0.85, f"Repairing soft keyframe {scene.id}")
            prompt = re.sub(
                r"shallow depth of field|soft focus|bokeh",
                "deep focus, crisp detail",
                scene.image_prompt,
                flags=re.I,
            )
            prompt = f"{prompt} Deep focus, crisp detail, everything sharp, no blur, no bokeh."
            raw = still_dir / f"{scene.id}_repair_raw.jpg"
            candidate = still_dir / f"{scene.id}_repair.jpg"
            try:
                meta = local_models.flux_image(
                    _image_prompt_clean(prompt), raw, width=896, height=1600,
                    seed=9000 + i * 101 + seed_bump,
                    steps=image_steps,
                    guidance=image_guidance,
                    negative_prompt=local_models.NEGATIVE_IMAGE_PROMPT,
                )
                _upscale(raw, candidate, storyboard.width, storyboard.height)
                raw.unlink(missing_ok=True)
                repaired = qc.image_sharpness(candidate)
                if repaired > score * 1.03:
                    candidate.replace(path)
                    art.render_thumb(thumb_dir / f"{scene.id}.jpg", path)
                    scene.image = rel(path)
                    scene.thumb = rel(thumb_dir / f"{scene.id}.jpg")
                    ctx.artifact("still", path, scene_id=scene.id, meta={
                        "backend": backend, "auto_repaired": True,
                        "sharpness_before": score, "sharpness": repaired,
                    })
                    ctx.log(f"{scene.id} · auto-repaired {score:.1f} → {repaired:.1f}")
                else:
                    candidate.unlink(missing_ok=True)
                    ctx.log(f"{scene.id} · repair {repaired:.1f} ≤ {score:.1f}, kept original")
            except Exception as exc:  # noqa: BLE001
                raw.unlink(missing_ok=True)
                candidate.unlink(missing_ok=True)
                ctx.log(f"{scene.id} · auto-repair failed: {exc}", "warn")

    ctx.write("storyboard.json", storyboard.model_dump())
    ctx.artifact("storyboard", ctx.dir / "storyboard.json")
    ctx.report(1.0, f"{len(storyboard.scenes)} keyframes", force=True)


def _clean_subject(text: str) -> str:
    """Turn a motif into a positive noun phrase for an I2V prompt."""
    text = re.sub(r"\s+", " ", text or "").strip().rstrip(".")
    # I2V prompts work better when they describe what is present, not a list of
    # negations. The still already guarantees an empty frame.
    text = re.sub(
        r",?\s*\b(?:no|without|zero)\s+(?:people|persons?|hands?|faces?|text|logos?|"
        r"watermarks?|captions?|signage)\b",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"\s*,\s*,+", ", ", text).strip(" ,")
    text = re.sub(
        r"^(?:a|an|the)?\s*(?:wide|cinematic|slow)\s+(?:shot|view|tracking shot)\s+(?:of\s+)?",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"^(?:a|an|the)\s+", "", text, flags=re.I)
    text = re.sub(r"^(?:wide|cinematic|slow)\s+", "", text, flags=re.I)
    return text[:220].strip()


def _camera_sentence(motion: str) -> str:
    text = (motion or "").lower()
    if any(key in text for key in ("push in", "dolly in", "zoom in")):
        return (
            "The camera pushes in slowly and steadily, a smooth continuous dolly move "
            "that ends on a slightly tighter view of the same structure."
        )
    if any(key in text for key in ("pull out", "pull back", "dolly out", "zoom out")):
        return (
            "The camera pulls back slowly and evenly, ending on a wider view of the "
            "same space."
        )
    if "pan" in text:
        return (
            "The camera pans slowly and evenly across the scene, ending on the "
            "opposite side of the same space."
        )
    if any(key in text for key in ("track", "truck")):
        return (
            "The camera tracks slowly and smoothly past the scene, ending further "
            "along the same path."
        )
    if any(key in text for key in ("drift", "float")):
        return "The camera drifts almost imperceptibly, keeping the frame steady."
    return "The camera makes one slow, controlled move and then holds."


def _ltx_frames(duration: float) -> int:
    """Short scenes do not need a 5 s hero clip; 81/97 frames cut render time."""
    if duration >= 4.9:
        return 121
    if duration >= 4.0:
        return 97
    return 81


def _ltx_i2v_prompt(scene: Any, hero_safe: bool) -> str:
    """A single flowing I2V paragraph: shot, atmosphere, motion, camera, hold.

    LTX image-to-video already knows what the still looks like. The prompt's job is
    to describe what CHANGES: light, atmosphere, parallax and one clear camera move.
    The official guide recommends 4-8 present-tense sentences and a single take.
    """
    subject = _clean_subject(
        getattr(scene, "video_subject", "") or getattr(scene, "image_prompt", "")
        or getattr(scene, "narration", "")
    ) or "the scene"
    camera = _camera_sentence(getattr(scene, "motion_prompt", ""))
    lower = subject.lower()
    if hero_safe:
        opening = f"A wide architectural or landscape shot of {subject}."
        mood = (
            "The frame is empty and unoccupied, with clean geometry, deep focus, "
            "practical light and fine film grain."
        )
    elif lower.startswith(("close-up", "macro", "detail")):
        opening = f"A cinematic shot with {subject}."
        mood = "The frame is quiet, with deep focus, practical light and fine film grain."
    else:
        opening = f"A cinematic shot of {subject}."
        mood = "The frame is quiet, with deep focus, practical light and fine film grain."
    return (
        f"{opening} {mood} {camera} "
        "Light shifts slowly across the surfaces while fine dust and atmosphere drift through the air. "
        "Gentle parallax separates the foreground from the distant structure, and the composition stays stable. "
        "One continuous take holds on the same space, calm and cinematic."
    )


def stage_motion(ctx: Ctx) -> None:
    _memory_gate(ctx, required_gb=8.0)
    storyboard = Storyboard.model_validate(ctx.data("storyboard.json"))
    backend = settings()["backends"].get("motion", "none")
    hero_safe = bool(storyboard.hero_safe or ctx.options.get("hero_safe"))
    ai_scenes = [s for s in storyboard.scenes if s.visual_type == "ai_video"]
    if backend == "none" or not ai_scenes:
        for scene in ai_scenes:
            scene.visual_type = "still"
        ctx.write("storyboard.json", storyboard.model_dump())
        ctx.artifact("storyboard", ctx.dir / "storyboard.json")
        ctx.report(1.0, "Renderer motion (no diffusion clips)", force=True)
        return

    status = local_models.status()
    if not status.get("ltx"):
        for scene in ai_scenes:
            scene.visual_type = "still"
        ctx.write("storyboard.json", storyboard.model_dump())
        ctx.artifact("storyboard", ctx.dir / "storyboard.json")
        ctx.log("LTX I2V unavailable · renderer motion", "warn")
        ctx.report(1.0, "Renderer motion (no diffusion clips)", force=True)
        return

    clip_dir = ctx.dir / "clips"
    clip_dir.mkdir(parents=True, exist_ok=True)
    for index, scene in enumerate(ai_scenes):
        ctx.report((index + 0.1) / max(1, len(ai_scenes)),
                   f"Hero clip {index + 1}/{len(ai_scenes)}")
        raw = clip_dir / f"{scene.id}_raw.mp4"
        out = clip_dir / f"{scene.id}.mp4"
        try:
            if not scene.image or not (ROOT / scene.image).exists():
                raise RuntimeError("approved still missing")
            best_seed = 42 + index
            best_jump = 999.0
            meta = {}
            for attempt in range(2):
                candidate = clip_dir / f"{scene.id}_raw_{attempt}.mp4"
                motion_prompt = _ltx_i2v_prompt(scene, hero_safe)
                frames = _ltx_frames(scene.duration)
                meta = local_models.ltx_i2v(
                    motion_prompt, ROOT / scene.image, candidate,
                    width=1280 if storyboard.mode == "longform" else 704,
                    height=720 if storyboard.mode == "longform" else 1280,
                    frames=frames,
                    seed=best_seed + attempt * 101,
                )
                meta["prompt"] = motion_prompt
                meta["frames"] = frames
                jump = qc.clip_colour_jump(candidate)
                ctx.log(
                    f"{scene.id} · take {attempt + 1}: colour jump {jump:.0f}/255, "
                    f"sharpness {qc.clip_sharpness(candidate):.0f}",
                )
                if jump < best_jump:
                    best_jump = jump
                    raw.unlink(missing_ok=True)
                    candidate.replace(raw)
                    best_seed = 42 + index
                else:
                    candidate.unlink(missing_ok=True)
                if jump <= 26:
                    break
            meta["colour_jump"] = best_jump
            check([
                "ffmpeg", "-y", "-loglevel", "error",
                "-stream_loop", "-1", "-i", str(raw),
                "-t", f"{scene.duration:.3f}",
                "-vf",
                f"scale={storyboard.width}:{storyboard.height}:flags=lanczos,"
                "unsharp=5:5:1.0:5:5:0.0,cas=0.3",
                "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                "-pix_fmt", "yuv420p", "-r", str(storyboard.fps),
                "-an", str(out),
            ], timeout=900)
            raw.unlink(missing_ok=True)
            scene.clip = rel(out)
            scene.visual_type = "ai_video"
            ctx.artifact("clip", out, scene_id=scene.id, meta=meta)
            ctx.log(f"{scene.id} · {meta.get('engine', 'video')} {meta.get('seconds')}s")
        except Exception as exc:  # noqa: BLE001
            ctx.log(f"{scene.id} · video failed, keeping still: {exc}", "warn")
            scene.visual_type = "still"

    ctx.write("storyboard.json", storyboard.model_dump())
    ctx.artifact("storyboard", ctx.dir / "storyboard.json")
    ctx.report(1.0, f"{len(ai_scenes)} hero clips", force=True)


def stage_music(ctx: Ctx) -> None:
    storyboard = Storyboard.model_validate(ctx.data("storyboard.json"))
    backend = settings()["backends"].get("music", "synth")
    if backend in HEAVY:
        _memory_gate(ctx)
    ctx.report(0.1, "Composing score")
    music_cfg = ctx.channel.get("defaults", {}).get("music") or {}
    path = ctx.dir / "audio/music.wav"
    audio.build_music(
        path,
        storyboard.total_duration + 0.8,
        bpm=int(music_cfg.get("bpm", 96)),
        energy=float(music_cfg.get("energy", 0.35)),
    )
    ctx.artifact("music", path)
    ctx.report(1.0, "Score ready", force=True)


def stage_sfx(ctx: Ctx) -> None:
    storyboard = Storyboard.model_validate(ctx.data("storyboard.json"))
    style = str((ctx.channel.get("defaults") or {}).get("sfx_style") or "minimal").lower()
    events: list[dict[str, Any]] = [{"kind": "impact", "at": 0.0, "gain": 0.20}]
    if style == "cinematic":
        events.insert(0, {
            "kind": "ambience", "at": 0.0, "gain": 0.018,
            "duration": storyboard.total_duration,
        })
        for i, scene in enumerate(storyboard.scenes):
            if i:
                events.append({"kind": "whoosh", "at": max(0.0, scene.start - 0.34), "gain": 0.12})
        events.append({"kind": "riser", "at": max(0.0, storyboard.total_duration - 2.2), "gain": 0.18})
    path = ctx.dir / "audio/sfx.wav"
    audio.build_sfx(path, events, storyboard.total_duration)
    ctx.artifact("sfx", path)
    ctx.report(1.0, f"{len(events)} sound cues", force=True)


def stage_assemble(ctx: Ctx) -> None:
    _memory_gate(ctx, required_gb=5.0)
    storyboard = Storyboard.model_validate(ctx.data("storyboard.json"))
    ctx.report(0.05, "Mixing audio")
    mix = audio.build_mix(
        ctx.dir / "audio/narration.wav",
        ctx.dir / "audio/music.wav",
        ctx.dir / "audio/sfx.wav",
        ctx.dir / "audio/mix.wav",
    )
    ctx.artifact("mix", mix)
    if not render.remotion_ready():
        raise RuntimeError(
            "Remotion is not installed. Run: cd renderer && npm install"
        )
    ctx.report(0.15, "Staging assets")
    if storyboard.mode == "longform":
        props = render.build_props(ctx.project, storyboard.model_dump(), ctx.channel, mix)
        preview = ctx.dir / "renders/preview.mp4"
        ctx.report(0.25, f"Rendering {human_time(props['duration'])} documentary")
        render.render(
            ctx.project["id"],
            ROOT / "renderer/props" / f"{ctx.project['id']}.json",
            preview, composition="Documentary", crf=21,
        )
        ctx.artifact("preview", preview)
        ctx.report(1.0, "Documentary preview rendered", force=True)
        return

    pass1 = ctx.dir / "renders/_pass1.mp4"
    props = render.build_props(ctx.project, storyboard.model_dump(), ctx.channel, mix)
    ctx.report(0.25, f"Rendering {human_time(props['duration'])} of video · pass 1")
    render.render(ctx.project["id"], ROOT / "renderer/props" / f"{ctx.project['id']}.json", pass1)

    # Capture the exact first frame. Re-rendering with that frame as the tail
    # makes the loop pixel-matched instead of "same still, different overlays".
    loop_frame = ctx.dir / "renders/loop_frame.jpg"
    check([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(pass1),
        "-vf", "select=eq(n\\,0)", "-frames:v", "1", "-q:v", "2", str(loop_frame),
    ], timeout=120)
    ctx.log("loop frame captured from pass 1")

    props = render.build_props(
        ctx.project, storyboard.model_dump(), ctx.channel, mix, loop_image=loop_frame,
    )
    preview = ctx.dir / "renders/preview.mp4"
    ctx.report(0.7, f"Rendering {human_time(props['duration'])} of video · loop pass")
    render.render(ctx.project["id"], ROOT / "renderer/props" / f"{ctx.project['id']}.json", preview)
    pass1.unlink(missing_ok=True)
    ctx.artifact("preview", preview)
    ctx.artifact("loop_frame", loop_frame)
    ctx.report(1.0, "Preview rendered", force=True)


def stage_qc(ctx: Ctx) -> None:
    storyboard = Storyboard.model_validate(ctx.data("storyboard.json"))
    preview = ctx.dir / "renders/preview.mp4"
    ctx.report(0.3, "Checking format, audio, pacing")
    report: QCReport = qc.inspect(preview, storyboard.model_dump())
    ctx.write("qc.json", report.model_dump())
    ctx.artifact("qc", ctx.dir / "qc.json")
    state = "passed" if report.passed else "needs review"
    ctx.report(1.0, f"QC {report.score}/100 · {state}", force=True)


def stage_review(ctx: Ctx) -> None:
    ctx.report(0.2, "Watching the cut")
    storyboard = Storyboard.model_validate(ctx.data("storyboard.json"))
    qc_data = ctx.data("qc.json") or {}
    try:
        result = review.review_cut(ctx.dir / "renders/preview.mp4", storyboard.model_dump(), qc_data)
    except Exception as exc:  # noqa: BLE001
        result = {"error": str(exc)[:500]}
    ctx.write("review.json", result)
    ctx.artifact("review", ctx.dir / "review.json")
    if result.get("error"):
        ctx.report(1.0, "AI review unavailable · continuing", force=True)
    else:
        verdict = result.get("verdict", "unknown")
        ctx.report(1.0, f"AI review · {verdict} · {len(result.get('issues', []))} notes", force=True)


def stage_master(ctx: Ctx) -> None:
    qc_data = ctx.data("qc.json") or {}
    if qc_data:
        report = QCReport.model_validate(qc_data)
        blocking = qc.blocking_issues(report)
        if blocking and not os.getenv("STUDIO_ALLOW_QC_WARNINGS"):
            labels = ", ".join(f"{item.label} ({item.status})" for item in blocking)
            raise RuntimeError(f"QC gate blocked: {labels}")
        if blocking:
            ctx.log(f"QC warnings overridden: {len(blocking)}", "warn")
    _memory_gate(ctx, required_gb=5.0)
    ctx.report(0.1, "Encoding master")
    storyboard = Storyboard.model_validate(ctx.data("storyboard.json"))
    out = ctx.dir / "renders/final.mp4"
    audio.master(
        ctx.dir / "renders/preview.mp4",
        out,
        width=storyboard.width,
        height=storyboard.height,
        fps=storyboard.fps,
        crf=max(int(settings()["render"].get("crf", 18)), 21) if storyboard.mode == "longform"
        else int(settings()["render"].get("crf", 18)),
    )
    ctx.artifact("final", out)

    # Sidecars
    first = storyboard.scenes[0]
    if first.image and (ROOT / first.image).exists():
        import shutil

        shutil.copy2(ROOT / first.image, ctx.dir / "cover.jpg")
        ctx.artifact("cover", ctx.dir / "cover.jpg")

    _write_srt(ctx, storyboard)
    ctx.artifact("subtitles", ctx.dir / "subtitles.srt")

    script = Script.model_validate(ctx.data("script.json"))
    hashtags = _hashtags(ctx)
    (ctx.dir / "caption.txt").write_text(
        f"{script.hook}\n\n{script.thesis}\n\n{script.cta}\n\n{hashtags}\n"
    )
    (ctx.dir / "hashtags.txt").write_text(hashtags + "\n")
    ctx.artifact("caption", ctx.dir / "caption.txt")
    ctx.artifact("hashtags", ctx.dir / "hashtags.txt")

    manifest = {
        "project": ctx.project["id"],
        "title": script.title,
        "channel": ctx.project["channel"],
        "template": ctx.project["template"],
        "idea": ctx.project["idea"],
        "duration": storyboard.total_duration,
        "generated_by": script.generated_by,
        "research_verified": bool((ctx.data("brief.json") or {}).get("verified")),
        "stages": {s: "done" for s, _ in STAGES},
        "outputs": {
            "final": rel(out),
            "preview": rel(ctx.dir / "renders/preview.mp4"),
            "cover": rel(ctx.dir / "cover.jpg"),
            "captions": rel(ctx.dir / "subtitles.srt"),
        },
    }
    ctx.write("manifest.json", manifest)
    ctx.artifact("manifest", ctx.dir / "manifest.json")
    db.execute(
        "UPDATE projects SET status='done', updated_at=?, finished_at=? WHERE id=?",
        (db.now(), db.now(), ctx.project["id"]),
    )
    ctx.report(1.0, "Master ready", force=True)
    notify.export_master(ctx.project["id"])


def _upscale(source: Path, dest: Path, width: int, height: int) -> None:
    from PIL import Image, ImageFilter

    with Image.open(source) as img:
        img = img.convert("RGB").resize((width, height), Image.LANCZOS)
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=85, threshold=3))
        img.save(dest, "JPEG", quality=93, subsampling=0, optimize=True)


def _memory_gate(ctx: Ctx, required_gb: float = 6.0, wait_seconds: int = 120) -> None:
    """Wait for usable memory before a diffusion job, then proceed anyway."""
    disk = free_gb()
    if disk < 5:
        raise RuntimeError(f"Only {disk:.1f} GB free — refusing to generate")
    waited = 0
    ram = available_ram_gb()
    while ram and ram < required_gb and waited < wait_seconds:
        ctx.log(f"Waiting for memory · {ram:.1f} GB available", "warn")
        time.sleep(15)
        waited += 15
        ram = available_ram_gb()
    if ram and ram < required_gb:
        ctx.log(f"Continuing under memory pressure · {ram:.1f} GB", "warn")


def _write_srt(ctx: Ctx, storyboard: Storyboard) -> Path:
    def stamp(seconds: float) -> str:
        ms = int(round(seconds * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    lines = []
    index = 1
    for scene in storyboard.scenes:
        chunk: list[dict[str, Any]] = []
        for raw_word in scene.words:
            word = raw_word.model_dump() if hasattr(raw_word, "model_dump") else dict(raw_word)
            chunk.append(word)
            if len(chunk) >= 6 or str(word.get("word", "")).endswith((".", "?", "!")):
                lines.append(
                    f"{index}\n{stamp(chunk[0]['start'])} --> {stamp(chunk[-1]['end'])}\n"
                    + " ".join(w["word"] for w in chunk)
                    + "\n"
                )
                index += 1
                chunk = []
        if chunk:
            lines.append(
                f"{index}\n{stamp(chunk[0]['start'])} --> {stamp(chunk[-1]['end'])}\n"
                + " ".join(w["word"] for w in chunk)
                + "\n"
            )
            index += 1
    path = ctx.dir / "subtitles.srt"
    path.write_text("\n".join(lines))
    return path


def _hashtags(ctx: Ctx) -> str:
    domain = ctx.channel.get("domain") or {}
    tags = [f"#{t}" for t in (domain.get("hashtags") or [])]
    niche = ctx.channel.get("niche", "business").replace("_", "")
    if _longform(ctx):
        tags += [f"#{niche}", "#documentary", "#history"]
    else:
        tags += [f"#{niche}", "#shorts", "#reels"]
    seen = []
    for tag in tags:
        clean = re.sub(r"[^#A-Za-z0-9]", "", tag)
        if clean not in seen:
            seen.append(clean)
    return " ".join(seen[:12])


STAGE_FUNCS: dict[str, Callable[[Ctx], None]] = {
    "research": stage_research,
    "script": stage_script,
    "voice": stage_voice,
    "align": stage_align,
    "storyboard": stage_storyboard,
    "stills": stage_stills,
    "motion": stage_motion,
    "music": stage_music,
    "sfx": stage_sfx,
    "assemble": stage_assemble,
    "qc": stage_qc,
    "review": stage_review,
    "master": stage_master,
}


# --------------------------------------------------------------------------- runner

class Runner:
    def __init__(self) -> None:
        self.queue: queue.Queue[str] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._current: str | None = None
        self._stop = False
        self.paused = False

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop = False
            self._thread = threading.Thread(target=self._loop, name="studio-runner", daemon=True)
            self._thread.start()

    def enqueue(self, project_id: str) -> None:
        self.start()
        db.execute(
            "UPDATE projects SET status='queued', updated_at=? WHERE id=? AND status IN ('draft','failed','rejected','queued')",
            (db.now(), project_id),
        )
        self.queue.put(project_id)

    def _loop(self) -> None:
        while not self._stop:
            try:
                project_id = self.queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if self.paused:
                self.queue.put(project_id)
                time.sleep(2)
                continue
            self._current = project_id
            try:
                self._run(project_id)
            except Exception:  # noqa: BLE001
                db.add_event(project_id, None, traceback.format_exc()[-1200:], "error")
            finally:
                self._current = None
                self.queue.task_done()

    def _run(self, project_id: str) -> None:
        project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
        if not project or project["status"] == "rejected":
            return
        db.execute("UPDATE projects SET status='running', started_at=COALESCE(started_at,?) WHERE id=?",
                   (db.now(), project_id))
        db.add_event(project_id, None, "Run started")

        for stage, label in STAGES:
            project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
            if not project:
                return
            if project["status"] == "rejected":
                db.add_event(project_id, None, "Rejected by reviewer")
                return
            job = db.one("SELECT * FROM jobs WHERE project_id=? AND stage=?", (project_id, stage))
            if not job:
                # Backward-compatible: add stages introduced after the project was created.
                db.execute(
                    "INSERT OR IGNORE INTO jobs(project_id, stage, seq, status) VALUES(?,?,?,?)",
                    (project_id, stage, STAGE_ORDER[stage], "pending"),
                )
                job = db.one("SELECT * FROM jobs WHERE project_id=? AND stage=?", (project_id, stage))
            if not job:
                continue
            if job["status"] == "done" and _artifacts_present(project_id, stage):
                continue

            if stage in GATES:
                gate = GATES[stage]
                approved = db.one(
                    "SELECT * FROM approvals WHERE project_id=? AND gate=? AND status='approved' "
                    "ORDER BY id DESC LIMIT 1", (project_id, gate)
                )
                if not approved:
                    db.execute("UPDATE jobs SET status='waiting', message=? WHERE id=?",
                               ("Waiting for review", job["id"]))
                    db.execute("UPDATE projects SET status=?, stage=?, updated_at=? WHERE id=?",
                               (f"awaiting_gate_{gate}", stage, db.now(), project_id))
                    db.add_event(project_id, stage, "Waiting for your review", "gate")
                    notify.notify_gate(project_id, gate)
                    return
                db.execute("UPDATE jobs SET status='done', progress=1, message='Approved' WHERE id=?",
                           (job["id"],))
                db.execute("UPDATE projects SET status='running', updated_at=? WHERE id=?",
                           (db.now(), project_id))
                continue

            ctx = Ctx(project, stage, int(job["id"]))
            db.execute(
                "UPDATE jobs SET status='running', progress=0, message='', started_at=?, error=NULL WHERE id=?",
                (db.now(), job["id"]),
            )
            db.execute("UPDATE projects SET stage=?, status='running', updated_at=? WHERE id=?",
                       (stage, db.now(), project_id))
            db.add_event(project_id, stage, f"{label} started")
            started = time.time()
            try:
                STAGE_FUNCS[stage](ctx)
            except Exception as exc:  # noqa: BLE001
                message = f"{type(exc).__name__}: {exc}"
                db.execute("UPDATE jobs SET status='failed', error=?, ended_at=? WHERE id=?",
                           (message[-1500:], db.now(), job["id"]))
                db.execute("UPDATE projects SET status='failed', error=?, updated_at=? WHERE id=?",
                           (message[-1500:], db.now(), project_id))
                db.add_event(project_id, stage, message, "error")
                notify.notify_failure(project_id, stage, message)
                return
            elapsed = time.time() - started
            db.execute(
                "UPDATE jobs SET status='done', progress=1, ended_at=? WHERE id=?",
                (db.now(), job["id"]),
            )
            db.add_event(project_id, stage, f"{label} done in {human_time(elapsed)}")
        db.execute("UPDATE projects SET status='done', updated_at=? WHERE id=? AND status='running'",
                   (db.now(), project_id))


def _artifacts_present(project_id: str, stage: str) -> bool:
    row = db.one("SELECT path FROM artifacts WHERE project_id=? AND stage=? LIMIT 1",
                 (project_id, stage))
    if not row:
        return True  # gates / skipped stages have no artifact
    return (ROOT / row["path"]).exists()


RUNNER = Runner()


# --------------------------------------------------------------------------- project ops

def create_project(channel_slug: str, idea: str, template: str | None = None,
                   options: dict[str, Any] | None = None) -> dict[str, Any]:
    channel = load_channel(channel_slug)
    defaults = channel.get("defaults") or {}
    pool = defaults.get("template_pool") or []
    template_id = template or (pool[0] if pool else next(iter(channel["templates"]), "contrarian"))
    if template_id not in channel["templates"]:
        template_id = next(iter(channel["templates"]), template_id)

    project_id = new_project_id(idea)
    title = idea.strip()[:90]
    now = db.now()
    db.execute(
        """INSERT INTO projects(id, slug, channel, title, idea, template, status, stage,
                                options_json, created_at, updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (project_id, project_id, channel_slug, title, idea.strip(), template_id,
         "draft", None, db.dumps(options or {}), now, now),
    )
    for seq, (stage, _) in enumerate(STAGES):
        db.execute(
            "INSERT INTO jobs(project_id, stage, seq, status) VALUES(?,?,?,?)",
            (project_id, stage, seq, "pending"),
        )
    directory = PROJECTS / project_id
    for sub in ("audio", "stills", "thumbs", "clips", "renders"):
        (directory / sub).mkdir(parents=True, exist_ok=True)
    db.add_event(project_id, None, "Project created")
    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    return project or {}


def approve(project_id: str, gate: str, decision: str, feedback: str = "") -> dict[str, Any]:
    decision = "approved" if decision in ("approve", "approved", "yes") else "rejected"
    gate = gate.lower().replace("gate_", "")
    stage = f"gate_{gate}"
    db.execute(
        "INSERT INTO approvals(project_id, gate, status, feedback, created_at) VALUES(?,?,?,?,?)",
        (project_id, gate, decision, feedback, db.now()),
    )
    job = db.one("SELECT * FROM jobs WHERE project_id=? AND stage=?", (project_id, stage))
    if job:
        db.execute(
            "UPDATE jobs SET status=?, message=?, ended_at=? WHERE id=?",
            ("done" if decision == "approved" else "rejected",
             feedback[:200] or decision, db.now(), job["id"]),
        )
    if feedback:
        db.execute(
            "INSERT INTO feedback(channel, project_id, scope, instruction, created_at) "
            "VALUES((SELECT channel FROM projects WHERE id=?),?,?,?,?)",
            (project_id, project_id, stage, feedback, db.now()),
        )
    if decision == "approved":
        db.execute("UPDATE projects SET status='queued', updated_at=? WHERE id=?",
                   (db.now(), project_id))
        db.add_event(project_id, stage, f"Approved {('with note: ' + feedback) if feedback else ''}".strip())
        RUNNER.enqueue(project_id)
    else:
        db.execute("UPDATE projects SET status='rejected', updated_at=? WHERE id=?",
                   (db.now(), project_id))
        db.add_event(project_id, stage, f"Rejected · {feedback or 'no note'}", "warn")
    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    return project or {}


def revise(project_id: str, scope: str, feedback: str = "") -> dict[str, Any]:
    """Reset a scope and everything downstream, then resume."""
    scene_part = scope.split(":", 1)[1] if ":" in scope else None
    scene_id = scene_part if scope.startswith("scene:") or scope.startswith("still:") else None
    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    if feedback or scene_id:
        options = db.loads(project["options_json"] if project else "{}", {})
        if feedback:
            options["feedback"] = feedback
        if scene_id and scope.startswith("still:"):
            regen = options.get("regen_scenes") or []
            if scene_id not in regen:
                regen.append(scene_id)
            options["regen_scenes"] = regen
        db.execute("UPDATE projects SET options_json=? WHERE id=?",
                   (db.dumps(options), project_id))
        project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    if scene_id:
        db.execute(
            "DELETE FROM artifacts WHERE project_id=? AND scene_id=?", (project_id, scene_id)
        )
        reset = ["stills", "motion", "assemble", "qc", "gate_b", "master"]
        stage = "stills"
    else:
        stage = _scope_to_stage(scope)
        start = STAGE_ORDER[stage]
        reset = [name for name, _ in STAGES[start:]]
        db.execute(
            "DELETE FROM artifacts WHERE project_id=? AND stage IN ("
            + ",".join("?" * len(reset)) + ")",
            (project_id, *reset),
        )

    for name in reset:
        db.execute(
            "UPDATE jobs SET status='pending', progress=0, message='', error=NULL "
            "WHERE project_id=? AND stage=?",
            (project_id, name),
        )
    db.execute("UPDATE projects SET status='queued', error=NULL, updated_at=? WHERE id=?",
               (db.now(), project_id))
    db.add_event(project_id, stage,
                 f"Revision requested · {scope}" + (f" · {feedback}" if feedback else ""))
    RUNNER.enqueue(project_id)
    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    return project or {}


def _scope_to_stage(scope: str) -> str:
    if scope.startswith("scene:"):
        return "stills"
    mapping = {
        "research": "research", "script": "script", "hook": "script",
        "voice": "voice", "storyboard": "storyboard", "stills": "stills",
        "motion": "motion", "music": "music", "sfx": "sfx", "edit": "assemble",
        "master": "master", "qc": "qc",
    }
    return mapping.get(scope, "script")


def telemetry() -> dict[str, Any]:
    """Stage timings from completed jobs; no extra telemetry backend needed."""
    rows = db.query(
        """SELECT j.stage, j.started_at, j.ended_at, p.channel
           FROM jobs j JOIN projects p ON p.id=j.project_id
           WHERE j.status='done' AND j.started_at IS NOT NULL AND j.ended_at IS NOT NULL"""
    )
    groups: dict[str, list[float]] = {}
    channels: dict[str, list[float]] = {}
    for row in rows:
        try:
            start = datetime.fromisoformat(row["started_at"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(row["ended_at"].replace("Z", "+00:00"))
            seconds = max(0.0, (end - start).total_seconds())
        except Exception:  # noqa: BLE001
            continue
        groups.setdefault(row["stage"], []).append(seconds)
        channels.setdefault(row["channel"], []).append(seconds)

    def summary(values: list[float]) -> dict[str, Any]:
        ordered = sorted(values)
        p95 = ordered[min(len(ordered) - 1, int(round(len(ordered) * 0.95)) - 1)]
        return {
            "count": len(ordered),
            "avg_seconds": round(sum(ordered) / len(ordered), 1),
            "p95_seconds": round(p95, 1),
            "last_seconds": round(ordered[-1], 1),
        }

    return {
        "stages": {stage: summary(values) for stage, values in sorted(groups.items())},
        "channels": {channel: summary(values) for channel, values in sorted(channels.items())},
        "jobs": len(rows),
    }


def project_status(project_id: str) -> dict[str, Any]:
    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    if not project:
        raise KeyError(project_id)
    return db.project_payload(project)
