"""`studio` command line."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import db, pipeline
from .config import ROOT, load_channel, list_channels, settings
from .util import available_ram_gb, free_gb, which

GREEN, RED, YELLOW, DIM, BOLD, RESET = (
    "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[1m", "\033[0m"
)


def ok(text: str) -> str:
    return f"{GREEN}✓{RESET} {text}"


def warn(text: str) -> str:
    return f"{YELLOW}!{RESET} {text}"


def bad(text: str) -> str:
    return f"{RED}✗{RESET} {text}"


def cmd_doctor(_: argparse.Namespace) -> int:
    from . import llm, render, research, voice

    print(f"\n{BOLD}Local Reels Studio · doctor{RESET}\n")
    checks = []
    checks.append((bool(which("ffmpeg") and which("ffprobe")), "ffmpeg + ffprobe", "brew install ffmpeg"))
    checks.append((bool(which("node")), "node", "brew install node"))
    checks.append((render.remotion_ready(), "Remotion renderer", "cd renderer && npm install"))
    voices = voice.installed_voices()
    checks.append((bool(voices), f"macOS voices ({len(voices)})", "install a system voice"))
    from . import local_models

    models = local_models.status()
    checks.append((models["kokoro"], "Kokoro 82M (local voice)", "python scripts/fetch_model.py mlx-community/Kokoro-82M-8bit models/Kokoro-82M-8bit"))
    checks.append((models["whisper"], "Whisper turbo (word timing)", "python scripts/fetch_model.py mlx-community/whisper-large-v3-turbo-asr-fp16 models/whisper-large-v3-turbo"))
    from .local_models import FLUX_MODEL_9B
    if (FLUX_MODEL_9B / "transformer/model.safetensors.index.json").exists():
        checks.append((True, "FLUX.2 klein 9B (keyframes)", "installed"))
    else:
        checks.append((models["flux"], "FLUX.2 klein 4B (keyframes)", "python scripts/fetch_model.py mlx-community/flux2-klein-4b-4bit models/flux2-klein-4b-4bit"))
    checks.append((models.get("ltx"), "LTX-2.3 I2V (hero video)", "install services/ltx-2-mlx + models/ltx-2.3-q4"))
    checks.append((llm.available(), "LLM API (script quality)", "set STUDIO_LLM_BASE_URL / API_KEY / MODEL"))
    checks.append((research.available(), "Research API (verified claims)", "set STUDIO_RESEARCH_API_KEY"))
    checks.append((free_gb() > 15, f"Disk {free_gb():.0f} GB free", "free space or move models to an SSD"))
    ram = available_ram_gb()
    checks.append((ram > 8, f"RAM {ram:.1f} GB available", "close memory-heavy apps"))

    for passed, label, hint in checks:
        print((ok if passed else warn)(label) + ("" if passed else f"  {DIM}→ {hint}{RESET}"))

    print(f"\n{BOLD}Backends{RESET}")
    for key, value in settings()["backends"].items():
        print(f"  {key:<10} {value}")

    print(f"\n{BOLD}Channels{RESET}")
    for channel in list_channels():
        pool = (channel.get("defaults") or {}).get("template_pool") or []
        print(f"  {channel['slug']:<12} {channel.get('name','')}  {DIM}{', '.join(pool)}{RESET}")

    print(f"\n{DIM}Models dir: {ROOT / 'models'} · projects: {ROOT / 'projects'}{RESET}\n")
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    from . import art, audio, local_models, voice
    from .config import channel_palette

    out_dir = ROOT / "var" / "bench"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    channel = load_channel(args.channel)
    palette = channel_palette(channel)
    voice_cfg = channel.get("voice") or {}
    real = local_models.status()
    print(f"\n{BOLD}Benchmark{RESET} · {args.channel} · real models where available\n")

    voice_path = out_dir / "voice.wav"
    t0 = time.time()
    if (voice_cfg.get("backend") or "").lower() == "kokoro" and real["kokoro"]:
        local_models.kokoro_tts("This is a benchmark of the local narrator.", voice_path, voice_cfg)
        engine = "Kokoro 82M (mlx-audio)"
    else:
        voice.synth_scene("This is a benchmark of the local narrator.", voice_path, voice_cfg)
        engine = "macOS say"
    results["voice"] = {"seconds": round(time.time() - t0, 2), "engine": engine}
    print(ok(f"narration · {results['voice']['seconds']}s · {engine}"))

    if real["whisper"]:
        t0 = time.time()
        local_models.whisper_words(voice_path, out_dir / "words.json")
        results["align"] = {"seconds": round(time.time() - t0, 2), "engine": "Whisper turbo"}
        print(ok(f"word alignment · {results['align']['seconds']}s · Whisper turbo"))

    if real["flux"] and not args.no_images:
        t0 = time.time()
        try:
            meta = local_models.flux_image(
                "dark cinematic server room, teal rim light, film grain", out_dir / "still.jpg",
                width=704, height=1248, seed=7,
            )
            results["stills"] = {"seconds": meta["seconds"], "engine": "FLUX.2 klein 4B 4-bit"}
            print(ok(f"keyframe 704×1248 · {meta['seconds']}s · FLUX.2 klein"))
        except Exception as exc:  # noqa: BLE001
            print(warn(f"FLUX failed: {exc}"))
    else:
        t0 = time.time()
        art.render_still(out_dir / "still.jpg", prompt="benchmark frame", palette=palette, seed=7)
        results["stills_procedural"] = {"seconds": round(time.time() - t0, 2), "engine": "Pillow"}
        print(ok(f"procedural still · {results['stills_procedural']['seconds']}s"))

    t0 = time.time()
    audio.build_music(out_dir / "music.wav", 10.0)
    results["music_synth"] = {"seconds": round(time.time() - t0, 2), "engine": "numpy"}
    print(ok(f"music (10s) · {results['music_synth']['seconds']}s · numpy"))

    if args.full:
        from . import render
        from .schemas import Storyboard

        t0 = time.time()
        story = Storyboard.model_validate({
            "title": "Bench", "channel": args.channel, "template": "contrarian",
            "total_duration": 3.0,
            "scenes": [{
                "id": "scene_01", "index": 0, "start": 0, "duration": 3,
                "narration": "bench", "caption": "BENCH", "image_prompt": "bench",
                "words": [{"word": "bench", "start": 0, "end": 1}],
                "image": "var/bench/still.jpg",
            }],
        })
        project = {"id": "bench", "slug": "bench", "title": "Bench"}
        props = render.build_props(project, story.model_dump(), channel, out_dir / "music.wav")
        render.render("bench", ROOT / "renderer/props/bench.json", out_dir / "bench.mp4")
        results["render_remotion"] = {"seconds": round(time.time() - t0, 2),
                                      "duration": props["duration"]}
        print(ok(f"remotion · {results['render_remotion']['seconds']}s"))

    (out_dir / "results.json").write_text(json.dumps(results, indent=2))
    print(f"\n{DIM}Saved to var/bench/results.json{RESET}\n")
    return 0


def cmd_bench_llm(args: argparse.Namespace) -> int:
    from .bench_llm import DEFAULT_MODELS, TOPICS, run

    models = [m.strip() for m in args.models.split(",")] if args.models else DEFAULT_MODELS
    run(models, TOPICS[: args.topics], top=args.top, apply_best=args.apply)
    return 0


def cmd_ideas(args: argparse.Namespace) -> int:
    import json as _json
    from . import ideas

    items = ideas.generate(args.channel, args.n)
    if args.json:
        print(_json.dumps(items, indent=2))
        return 0
    print(f"\n{BOLD}Ideas · {args.channel}{RESET}\n")
    for index, item in enumerate(items, 1):
        print(f"{index}. {item['title']}  {DIM}[{item['score']}/5]{RESET}")
        print(f"   {item['angle']}")
        print(f"   {DIM}hook: {item['hook']}{RESET}\n")
    return 0


def cmd_channel_new(args: argparse.Namespace) -> int:
    import shutil

    import yaml

    from .config import CHANNELS

    target = CHANNELS / args.slug
    if target.exists():
        print(bad(f"channel already exists: {args.slug}"))
        return 1
    source = CHANNELS / (args.source or "tech-ai")
    if not source.exists():
        print(bad(f"source channel not found: {source}"))
        return 1
    shutil.copytree(source, target, dirs_exist_ok=True)
    channel_path = target / "channel.yaml"
    channel = yaml.safe_load(channel_path.read_text()) or {}
    channel["slug"] = args.slug
    channel["name"] = args.name or args.slug.replace("-", " ").title()
    if args.niche:
        channel["niche"] = args.niche
    if args.positioning:
        channel["positioning"] = args.positioning
    channel_path.write_text(yaml.safe_dump(channel, sort_keys=False))
    brand_path = target / "brand.yaml"
    if brand_path.exists() and args.accent:
        brand = yaml.safe_load(brand_path.read_text()) or {}
        brand.setdefault("palette", {})["accent"] = args.accent
        brand["handle"] = args.handle or f"@{args.slug}"
        brand_path.write_text(yaml.safe_dump(brand, sort_keys=False))
    print(ok(f"channel created at channels/{args.slug}"))
    print(f"   edit {DIM}channels/{args.slug}/{{channel,brand,voice,domain}}.yaml{RESET}")
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    from . import ideas

    db.init_db()
    db.sync_channels()
    channel = load_channel(args.channel)
    count = args.count or int((channel.get("cadence") or {}).get("per_night", 3))
    proposals = ideas.generate(args.channel, count)
    made = []
    options = {"target_seconds": args.seconds} if args.seconds else {}
    if args.hero_safe:
        options["hero_safe"] = True
    pool = (channel.get("defaults") or {}).get("template_pool") or []
    previous_template = ""
    for index, item in enumerate(proposals[:count]):
        template = args.template or item.get("format") or (pool[index % len(pool)] if pool else None)
        if pool and template not in pool:
            template = pool[index % len(pool)]
        if len(pool) > 1 and template == previous_template:
            template = pool[(pool.index(template) + 1) % len(pool)]
        previous_template = template or ""
        project = pipeline.create_project(
            args.channel, item["title"], template, options,
        )
        if args.queue:
            db.execute("UPDATE projects SET status='queued', updated_at=? WHERE id=?",
                       (db.now(), project["id"]))
        made.append(project)
        print(f"{GREEN}✓{RESET} {project['id']}  {DIM}{project['template']}{RESET}  {item['title']}")
    print(f"\n{len(made)} projects created"
          + (" — queued for `studio serve` / `studio daemon`" if args.queue else ""))
    return 0


def cmd_calendar(args: argparse.Namespace) -> int:
    from . import ideas

    db.init_db(); db.sync_channels()
    channel = load_channel(args.channel)
    proposals = ideas.generate(args.channel, args.days)
    print(f"\n{BOLD}{channel.get('name', args.channel)} · next {len(proposals)} reels{RESET}\n")
    for index, item in enumerate(proposals, start=1):
        fmt = item.get("format") or "—"
        print(f"{index:>2}. {BOLD}{item['title']}{RESET}  {DIM}[{fmt}]{RESET}")
        if item.get("hook"):
            print(f"    hook: {item['hook']}")
        if item.get("promise"):
            print(f"    promise: {item['promise']}")
        if item.get("tension"):
            print(f"    tension: {item['tension']}")
        print()
    return 0


def cmd_new(args: argparse.Namespace) -> int:
    db.init_db()
    db.sync_channels()
    options = {"target_seconds": args.seconds} if args.seconds else {}
    if args.hero_safe:
        options["hero_safe"] = True
    project = pipeline.create_project(args.channel, args.idea, args.template, options)
    print(f"created {BOLD}{project['id']}{RESET} · {project['template']}")
    if not args.no_start:
        pipeline.RUNNER.enqueue(project["id"])
        print("queued. `studio serve` to watch, or `studio status` to poll.")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    db.init_db()
    project = db.one("SELECT * FROM projects WHERE id=?", (args.project,))
    if not project:
        matches = db.query("SELECT * FROM projects WHERE slug LIKE ? ORDER BY created_at DESC LIMIT 1",
                           (f"%{args.project}%",))
        if not matches:
            print(bad(f"no project matching {args.project}"))
            return 1
        project = matches[0]
    print(f"running {project['id']}")
    pipeline.RUNNER.enqueue(project["id"])
    last = None
    while True:
        row = db.one("SELECT status, stage FROM projects WHERE id=?", (project["id"],))
        if row and row != last:
            print(f"  {row['status']:<18} {row['stage'] or ''}")
            last = row
        if row and row["status"] in ("done", "failed", "rejected", "awaiting_gate_a", "awaiting_gate_b"):
            break
        time.sleep(1)
    final = db.one(
        "SELECT path FROM artifacts WHERE project_id=? AND kind='final' ORDER BY id DESC LIMIT 1",
        (project["id"],),
    )
    if final:
        print(ok(f"final → {final['path']}"))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    db.init_db()
    if args.project:
        project = db.one("SELECT * FROM projects WHERE id LIKE ? OR slug LIKE ? LIMIT 1",
                         (f"%{args.project}%", f"%{args.project}%"))
        if not project:
            print(bad("not found"))
            return 1
        payload = db.project_payload(project)
        print(f"\n{BOLD}{payload['title']}{RESET}  {DIM}{payload['id']}{RESET}")
        print(f"status: {payload['status']}   stage: {payload.get('stage') or '—'}")
        for job in payload["jobs"]:
            print(f"  {job['seq']:>2} {job['stage']:<12} {job['status']:<10} "
                  f"{int(job['progress'] * 100):>3}%  {job['message'][:50]}")
        return 0

    rows = db.query("SELECT * FROM projects ORDER BY created_at DESC LIMIT 20")
    if not rows:
        print("no projects yet")
        return 0
    print(f"\n{'ID':<44} {'STATUS':<18} {'STAGE':<12} TITLE")
    for row in rows:
        print(f"{row['id']:<44} {row['status']:<18} {row['stage'] or '—':<12} {row['title'][:40]}")
    print()
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    db.init_db()
    project = _resolve(args.project)
    pipeline.approve(project["id"], args.gate, "approved", args.feedback or "")
    print(ok(f"gate {args.gate} approved · resuming"))
    return 0


def cmd_reject(args: argparse.Namespace) -> int:
    db.init_db()
    project = _resolve(args.project)
    pipeline.approve(project["id"], args.gate, "rejected", args.feedback or "")
    print(warn(f"gate {args.gate} rejected"))
    return 0


def cmd_revise(args: argparse.Namespace) -> int:
    db.init_db()
    project = _resolve(args.project)
    pipeline.revise(project["id"], args.scope, args.feedback or "")
    print(ok(f"revising {args.scope}"))
    return 0


def _resolve(needle: str) -> dict:
    project = db.one("SELECT * FROM projects WHERE id=? OR slug=?", (needle, needle))
    if not project:
        rows = db.query("SELECT * FROM projects WHERE id LIKE ? ORDER BY created_at DESC LIMIT 1",
                        (f"%{needle}%",))
        project = rows[0] if rows else None
    if not project:
        raise SystemExit(f"no project matching {needle}")
    return project


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    print(f"\n{BOLD}Studio{RESET} → http://127.0.0.1:{args.port}\n")
    uvicorn.run("studio.api:app", host=args.host, port=args.port, reload=args.reload,
                log_level="info")
    return 0


def cmd_daemon(_: argparse.Namespace) -> int:
    from . import automation, notify

    db.init_db()
    db.sync_channels()
    pipeline.RUNNER.start()
    automation.start_scheduler()
    notify.start_poller()
    print("studio daemon running · ctrl-c to stop")
    try:
        while True:
            pending = db.query(
                "SELECT id FROM projects WHERE status='queued' ORDER BY created_at LIMIT 20"
            )
            for row in pending:
                pipeline.RUNNER.enqueue(row["id"])
            time.sleep(5)
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


def cmd_stats(_: argparse.Namespace) -> int:
    db.init_db()
    data = pipeline.telemetry()
    print(f"\n{BOLD}Stage timings{RESET}")
    for stage, row in data["stages"].items():
        print(f"  {stage:<12} n={row['count']:<3} avg={row['avg_seconds']:>7.1f}s  "
              f"p95={row['p95_seconds']:>7.1f}s")
    print(f"\n{DIM}{data['jobs']} completed stage jobs{RESET}\n")
    return 0


def cmd_perf(args: argparse.Namespace) -> int:
    from . import performance

    db.init_db()
    if args.action == "import":
        if not args.path:
            print(bad("usage: studio perf import <csv>")); return 1
        result = performance.import_csv(Path(args.path))
        print(ok(f"imported {result['imported']} rows") if result["ok"] else bad("import had errors"))
        for error in result["errors"]:
            print(f"  {DIM}{error}{RESET}")
        return 0 if result["ok"] else 1
    if args.action == "baseline":
        result = performance.baseline()
        print(json.dumps(result, indent=2))
        return 0
    if args.action == "learn":
        result = performance.learn()
        if args.json:
            print(json.dumps(result, indent=2)); return 0
        print(f"\n{BOLD}Performance learning{RESET} · {result['total_posts']} posts\n")
        for dimension, groups in (result.get("groups") or {}).items():
            if not groups:
                continue
            print(f"{BOLD}{dimension}{RESET}")
            for group in groups[:8]:
                print(f"  {group['value']:<22} n={group['n']:<3} "+
                      f"3s={group['three_sec_rate']:.1f}% "+
                      f"watch={group['avg_watch_pct']:.1f}% "+
                      f"shares/1k={group['share_rate']:.1f}")
            print()
        return 0
    rows = performance.list_rows()
    if args.json:
        print(json.dumps(rows, indent=2)); return 0
    if not rows:
        print(warn("no performance rows yet; import a CSV with `studio perf import <csv>`"))
        return 0
    print(f"\n{BOLD}Performance{RESET} · {len(rows)} rows\n")
    for row in rows[:30]:
        print(f"  {row['posted_at'][:10]:<11} {row['platform']:<10} "+
              f"{row['title'][:42]:<44} {row['views']:>7} views  "+
              f"3s {row['three_sec_rate']:>5.1f}%  "+
              f"shares/1k {row['share_rate']:>5.1f}")
    return 0


def cmd_channel(args: argparse.Namespace) -> int:
    if args.action == "list":
        for channel in list_channels():
            print(f"{channel['slug']:<14} {channel.get('name')}")
        return 0
    if args.action == "show":
        print(json.dumps(load_channel(args.slug), indent=2))
        return 0
    print("usage: studio channel list|show <slug>")
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="studio", description="Local Reels Studio")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="check the environment")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("bench", help="measure local backends")
    p.add_argument("--channel", default="tech-ai")
    p.add_argument("--full", action="store_true", help="also benchmark the Remotion render")
    p.add_argument("--no-images", action="store_true", help="skip the FLUX keyframe benchmark")
    p.set_defaults(func=cmd_bench)

    p = sub.add_parser("bench-llm", help="benchmark text models on script generation")
    p.add_argument("--models", default="", help="comma-separated model ids")
    p.add_argument("--topics", type=int, default=1)
    p.add_argument("--top", type=int, default=3)
    p.add_argument("--apply", action="store_true", help="save the winner to settings")
    p.set_defaults(func=cmd_bench_llm)

    p = sub.add_parser("batch", help="generate ideas and create projects")
    p.add_argument("--channel", required=True)
    p.add_argument("--count", type=int, help="default: channel cadence.per_night")
    p.add_argument("--template")
    p.add_argument("--seconds", type=float)
    p.add_argument(
        "--hero-safe",
        action="store_true",
        help="force hero clips into wide architecture/landscape shots (no people/hands/faces)",
    )
    p.add_argument("--queue", action="store_true", help="mark them queued for the daemon")
    p.set_defaults(func=cmd_batch)

    p = sub.add_parser("ideas", help="generate channel-aware ideas")
    p.add_argument("--channel", required=True)
    p.add_argument("--n", type=int, default=6)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_ideas)

    p = sub.add_parser("calendar", help="plan a week of reels without rendering")
    p.add_argument("--channel", required=True)
    p.add_argument("--days", type=int, default=7)
    p.set_defaults(func=cmd_calendar)

    p = sub.add_parser("new", help="create a project")
    p.add_argument("--channel", required=True)
    p.add_argument("--idea", required=True)
    p.add_argument("--template")
    p.add_argument("--seconds", type=float)
    p.add_argument(
        "--hero-safe",
        action="store_true",
        help="force hero clips into wide architecture/landscape shots (no people/hands/faces)",
    )
    p.add_argument("--no-start", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("run", help="run/resume a project")
    p.add_argument("project")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("stats", help="show stage timing telemetry")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("perf", help="import and learn from platform performance")
    p.add_argument("action", nargs="?", default="list", choices=["list", "import", "learn", "baseline"])
    p.add_argument("path", nargs="?")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_perf)

    p = sub.add_parser("status", help="show projects")
    p.add_argument("project", nargs="?")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("approve", help="approve a gate")
    p.add_argument("project")
    p.add_argument("--gate", required=True, choices=["a", "b"])
    p.add_argument("--feedback", default="")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("reject", help="reject a gate")
    p.add_argument("project")
    p.add_argument("--gate", required=True, choices=["a", "b"])
    p.add_argument("--feedback", default="")
    p.set_defaults(func=cmd_reject)

    p = sub.add_parser("revise", help="revise a scope")
    p.add_argument("project")
    p.add_argument("--scope", default="script")
    p.add_argument("--feedback", default="")
    p.set_defaults(func=cmd_revise)

    p = sub.add_parser("serve", help="run the API + UI")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--reload", action="store_true")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("daemon", help="run the worker only")
    p.set_defaults(func=cmd_daemon)

    p = sub.add_parser("channel", help="inspect or create channels")
    p.add_argument("action", nargs="?", default="list", choices=["list", "show", "new"])
    p.add_argument("slug", nargs="?")
    p.add_argument("--source", default="tech-ai")
    p.add_argument("--name")
    p.add_argument("--niche")
    p.add_argument("--positioning")
    p.add_argument("--accent")
    p.add_argument("--handle")
    p.set_defaults(func=lambda a: cmd_channel_new(a) if a.action == "new" else cmd_channel(a))

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001
        print(bad(str(exc)))
        return 1


if __name__ == "__main__":
    sys.exit(main())
