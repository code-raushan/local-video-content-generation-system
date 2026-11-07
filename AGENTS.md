# AGENTS.md — Local Reels Studio

A local-first pipeline that turns an idea into a finished vertical video (Instagram Reel /
YouTube Short), with human approval gates, per-channel configuration, and a local studio
UI. Heavy AI models run locally; text generation and research can use remote APIs.

**Machine target:** Apple Silicon, 24 GB unified memory. One heavy model at a time.
**Working dir:** repo root. Python via `.venv`, frontend via `web/`, renderer via `renderer/`.

---

## 1. Golden rules

1. **Never load two heavy models at once.** All model work goes through the GPU lock in
   `studio/orchestrator/scheduler.py`. If you add a model stage, spawn it as a subprocess
   and let it exit — do not hold weights in the daemon.
2. **Stages are pure and idempotent.** A stage consumes artifact hashes and writes new
   artifacts. Re-running a stage with the same inputs must produce the same logical output.
   This is what makes scene-level regeneration and crash recovery possible.
3. **Narration is the source of truth for timing.** Never trust LLM-declared durations.
   Script → TTS → alignment → scene durations.
4. **Nothing niche-specific in code.** Niche lives in `channels/<slug>/*.yaml`. If you
   find yourself writing `if niche == "tech"`, it belongs in a config field or a domain pack.
5. **No fabricated facts.** If research is unavailable, the brief is marked `unverified`
   and the critic must strip specific numbers/claims. Never invent statistics to sound good.
6. **Approval gates are UX, not an afterthought.** Gate A is cheap and early (script +
   storyboard + keyframes). Gate B is the final cut. Never render the master before B.
7. **The daemon must survive.** Everything is persisted in SQLite; a crash or reboot
   resumes from the last completed stage.

---

## 2. Repository map

```
studio/                 Python package (daemon, pipeline, API, CLI)
  config.py             channel + global config loading
  db.py                 SQLite schema, migrations, query helpers
  schemas.py            Pydantic contracts (Brief, Script, Storyboard, QCReport…)
  llm.py                OpenAI-compatible text adapter + deterministic fallback
  research.py           Parallel-style research adapter + local fallback
  art.py                procedural still generation (Pillow)
  voice.py              macOS `say` backend + mlx-audio adapter stub
  align.py              word-level timing (heuristic + whisper adapter stub)
  audio.py              music/SFX synthesis (numpy) + mixing
  render.py             Remotion invocation + asset staging
  qc.py                 ffprobe/ffmpeg quality checks
  pipeline.py           stage definitions + runner + scheduler
  events.py             event log + progress broadcasting
  api.py                FastAPI app (JSON API + static frontend)
  cli.py                `studio` command
renderer/               Remotion project (React) — the video composition
web/                    Vite + React studio UI
channels/<slug>/        channel.yaml, brand.yaml, voice.yaml, domain.yaml
templates/*.json        shared hybrid format templates
projects/<slug>/        per-project artifacts (gitignored)
models/                 model weights (gitignored, ideally external SSD)
var/                    studio.db, logs, locks, bench output (gitignored)
docs/                   ARCHITECTURE.md, DECISIONS.md, MODEL_SETUP.md
```

## 3. Commands

```bash
source .venv/bin/activate

studio doctor                 # environment + model readiness
studio bench                  # measure local backends (P0)
studio new --channel tech-ai --idea "..." [--no-start]
studio run <project>          # resume / start a project
studio status [<project>]     # queue + stage states
studio approve <project> --gate a|b [--feedback "..."]
studio reject  <project> --gate a|b --feedback "..."
studio revise  <project> --scope script|storyboard|scene:<id>|voice|music --feedback "..."
studio serve                  # API + UI on http://127.0.0.1:8787
studio daemon                 # background worker only
```

Frontend (dev): `cd web && pnpm dev` (proxies to :8787). Build: `pnpm build` → served by API.

## 4. Data model (SQLite, WAL)

- `channels(slug, name, config_json)` — mirrors `channels/<slug>/`
- `projects(id, slug, channel, title, idea, template, status, stage, options_json, …)`
- `jobs(id, project_id, stage, status, progress, message, seq, started_at, ended_at, error)`
- `artifacts(id, project_id, stage, scene_id, kind, path, meta_json)`
- `versions(id, project_id, n, script_json, storyboard_json, created_at)`
- `events(id, project_id, ts, level, stage, message)` — append-only log, polled by UI
- `approvals(id, project_id, gate, status, feedback, created_at)`

Project status: `draft → queued → running → awaiting_gate_a → awaiting_gate_b → rendering
→ done | failed | rejected`.

## 5. Pipeline

```
research → script → voice → align → storyboard → stills
        → [GATE A] → motion (optional AI clips) → music → sfx
        → assemble (Remotion) → qc → [GATE B] → master (ffmpeg)
```

- `motion` is skipped when a scene is marked `visual_type: still` (the renderer animates it).
- Every stage writes an artifact row; re-runs skip stages whose artifacts still exist.
- Revising a scope deletes only that scope's artifacts and downstream jobs.

## 6. Model backends

| Stage | Demo / fallback (always works) | Production (local, opt-in) |
|---|---|---|
| Script | deterministic structured writer | OpenCode Go API (`STUDIO_LLM_*`) |
| Research | local brief, marked unverified | Parallel Search (`STUDIO_RESEARCH_*`) |
| Stills | procedural editorial art (Pillow) | mflux FLUX.2 klein 4B / Qwen-Image |
| Motion | renderer Ken Burns (no clip) | FastMetal-5B (T2V), LTX-2.3 (I2V) |
| Voice | macOS `say` | VoxCPM2 / Qwen3-TTS via mlx-audio |
| Music | numpy synth score | ACE-Step |
| SFX | numpy synth | licensed library |
| Render | Remotion | Remotion |
| Master | ffmpeg | ffmpeg |

Backends are selected in `var/settings.yaml` or env; the demo path is the default so the
system is always testable end-to-end without downloads.

## 7. Conventions

- Python 3.12, type hints, no async in stage code (the runner is a thread).
- IDs: project slug `YYYYMMDD-<kebab-title>-<4hex>`.
- All paths in the DB are **relative to the repo root**.
- JSON artifacts are pretty-printed with a stable key order (sorted) for hashing.
- Log lines: `stage · message`. Keep user-facing messages short and concrete.
- Frontend: no component library. Design tokens live in `web/src/styles.css`.
- Never commit `models/`, `projects/`, `var/`, `.venv/`, `node_modules/`.

## 8. Quality bar (do not regress)

- 1080×1920, 30 fps, H.264 CRF 18, AAC 192k/48k, faststart.
- Captions visible for 100% of runtime, 2–4 words per card, inside safe area
  (top 220 px, bottom 320 px).
- Narration −16 LUFS integrated, true peak ≤ −1 dBTP; music ducked −18 dB under voice.
- Every cut ≤ 2.5 s; first frame carries the hook; final frame loops to the first.
- Automated QC must pass before master render; warnings are surfaced in the UI.

## 9. Known constraints (read before changing models)

- 24 GB total; ~14–16 GB realistically usable for weights. Image gen at large sizes can
  spike > 21 GB — cap at 896×1600 and upscale.
- Video diffusion is minutes per clip. This is an overnight-batch product, not interactive.
- `motion` clips from AI models are inconsistent across scenes; prefer stills + renderer
  motion for most shots and reserve AI video for 1–3 hero beats.
- macOS sleep kills jobs: run with `caffeinate`, plugged in, lid open.

## 10. When adding a stage

1. Add the stage name to `STAGES` in `pipeline.py` with an order.
2. Write a pure `run_<stage>(ctx)` that reports progress and writes artifacts via `ctx`.
3. Write a matching job row on project creation (the runner handles ordering).
4. Add a UI label + icon in `web/src/stages.ts`.
5. Add it to the tests in `tests/test_pipeline.py`.

## 11. GitHub remotes — push to both

This checkout has two remotes. **Every push must go to both**:

- `origin` — `xkit-labs-team/local-video-content-generation-system`
- `personal` — `code-raushan/local-video-content-generation-system`

The local Git config defaults to the `xkit-labs` credential, so the personal push
must explicitly use the `code-raushan` account. Use:

```bash
# org
GH_TOKEN=$(gh auth token --user xkit-labs) \
  git -c credential.username=xkit-labs push origin main

# personal
GH_TOKEN=$(gh auth token --user code-raushan) \
  git -c credential.username=code-raushan push personal main
```

Or run `scripts/push_all.sh`, which pushes the current branch to both remotes.
Do not remove or repoint either remote. If a push fails on one remote, fix it before
considering the push complete.
