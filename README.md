# Local Reels Studio

![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![Apple Silicon](https://img.shields.io/badge/Apple%20Silicon-M4%20Pro-000000?style=flat-square&logo=apple&logoColor=white)
![Local first](https://img.shields.io/badge/local--first-no%20cloud%20render-2ea44f?style=flat-square)
![Remotion](https://img.shields.io/badge/Remotion-4-0B84FF?style=flat-square)

A local-first pipeline that turns one idea into a finished vertical video — with two
human review gates, per-channel configuration, and a browser studio for progress,
approval and scene-level revision.

Built for Apple Silicon. Text and research can use hosted APIs; voice, timing, images,
video, editing and mastering run on the machine.

![Studio dashboard](docs/screenshots/dashboard.jpg)

| Gate A — story | Gate B — cut | Delivered |
|---|---|---|
| ![Gate A](docs/screenshots/gate-a.jpg) | ![Gate B](docs/screenshots/gate-b.jpg) | ![Delivery](docs/screenshots/delivery.jpg) |

### Latest reels, rendered locally on a 24 GB M4 Pro

One LTX image-to-video hero shot per reel, FLUX.2 klein 9B keyframes (4B fallback), Kokoro narration,
Whisper timing, authored kinetic captions and a Remotion edit. No cloud render,
no burned-in handle, no scene counter.

| Private credit | AI agents | Review bottleneck |
|---|---|---|
| ![Private credit reel](docs/screenshots/reel-credit.jpg) | ![AI agents reel](docs/screenshots/reel-agents.jpg) | ![Review bottleneck reel](docs/screenshots/reel-review.jpg) |
| **39.9 s** · QC 90 · money / mechanism | **40.0 s** · QC 100 · tech-ai / contrarian | **39.6 s** · QC 100 · tech-ai / mechanism |
| *"Private credit isn’t replacing banks. It’s changing who funds the loan."* | *"More tools can make an AI agent worse."* | *"AI did not remove the bottleneck. It moved it."* |

---

## Contents

- [What it does](#what-it-does)
- [Prerequisites](#prerequisites)
- [Setup](#setup)
- [Configuration](#configuration)
- [How it works](#how-it-works)
- [Components](#components)
- [The studio UI](#the-studio-ui)
- [Commands](#commands)
- [Channels](#channels)
- [Remote operation](#remote-operation)
- [Quality controls](#quality-controls)
- [Repository layout](#repository-layout)
- [Restrictions and known limits](#restrictions-and-known-limits)
- [Licensing and disclosure](#licensing-and-disclosure)
- [Testing](#testing)
- [Status](#status)

---

## What it does

Input: a channel + a specific idea, claim or question.

Output:

```
final.mp4          1080×1920, 30 fps, H.264 CRF 18, AAC 192k/48 kHz
cover.jpg          vertical cover frame
subtitles.srt      word-timed captions
caption.txt        hook + thesis + CTA + hashtags
hashtags.txt
manifest.json      models, settings, sources and artifact paths
```

Between input and output:

1. **Research** — optional sourced brief with real URLs.
2. **Script** — hook variants, structure, scene narration, scored by a critic.
3. **Voice** — local TTS; narration is the source of truth for timing.
4. **Alignment** — word timestamps for kinetic captions.
5. **Keyframes** — one local image per scene, plus b-roll for long scenes.
6. **Gate A** — you approve the story before expensive rendering.
7. **Motion + sound** — optional AI hero clips, camera moves, score, SFX.
8. **Edit** — Remotion composition at 1080×1920.
9. **QC** — format, codec, loudness, peak, black frames, loop, pacing, captions.
10. **Gate B** — you watch the cut, regenerate individual scenes, then export.

The design choice that matters: **AI video is used for 1–3 hero beats, not the whole
reel.** Stills with designed camera motion, typography and motion graphics carry the
rest. On 24 GB that is both faster and better-looking than full diffusion video.

---

## Prerequisites

### Hardware

| Requirement | Notes |
|---|---|
| Apple Silicon Mac | M1/M2/M3/M4/M5. MLX is Apple-only. |
| 24 GB unified memory | Tested target. 16 GB works for audio/image; video is tight. |
| 50–60 GB free disk | ~30 GB models + venvs + media. More for a library of reels. |
| macOS 15+ | Built and tested on macOS 26.6. |
| Power + `caffeinate` | Overnight runs must not sleep. |

This is a single-machine system. There is no Docker, Redis, Celery or Kubernetes.

### Software

```bash
brew install ffmpeg node npm aria2 git
brew install uv                      # or: curl -LsSf https://astral.sh/uv/install.sh | sh
node --version                       # 20+ (tested on 24)
ffmpeg -version
uv --version
```

Optional:

```bash
brew install rclone                  # Google Drive export
brew install tailscale               # phone access over a tailnet
```

`git-lfs` is **not** required. Model downloads use `aria2c` with parallel ranges.

---

## Channel portfolio

The repository ships with two seeded channels and five research-backed channels:

| Channel | Mode | Niche |
|---|---|---|
| Signal / Noise (`tech-ai`) | Shorts | AI/business |
| The Margin (`money`) | Shorts | money/finance |
| Quiet Systems (`quiet-systems`) | Shorts | psychology/behaviour |
| Small Bets (`small-bets`) | Shorts | business decisions |
| The War Ledger (`war-ledger`) | Long-form | military history/geopolitics |
| Before It Existed (`before-existed`) | Long-form | everyday history |
| The Machine Room (`machine-room`) | Long-form | engineering explainers |
| First Principles (`first-principles`) | Long-form | science/technical concepts |
| Bharat Atlas (`bharat-atlas`) | Long-form | Indian history/civilisation |
| The Long Arc (`long-arc`) | Long-form | world history |

The house style is **Field Atlas**: map plates, cutaways, labeled callouts and a
consequence-led chapter structure. Read `docs/FIELD_ATLAS.md`.

![Field Atlas system-profile pilot](docs/screenshots/field-atlas.jpg)

The research and 30-day test plan are in `docs/NICHE_RESEARCH_NOV2026.md`.
Long-form uses 1920×1080, chaptered scripts, one landscape still per chapter, an
optional LTX hero clip on the cold open (Off / 1 / 2 via the AI motion switch) and
the `Documentary` Remotion composition.

```bash
studio new --channel war-ledger \
  --idea "How the Strait of Hormuz became a chokepoint" \
  --template documentary --seconds 900
```

## Setup

### One-command setup

```bash
git clone https://github.com/xkit-labs-team/local-video-content-generation-system.git
cd local-video-content-generation-system

./scripts/bootstrap.sh --with-models   # app + UI + all local weights (~32 GB)
# or
./scripts/bootstrap.sh                 # app + UI; install weights later from Settings → Models

source .venv/bin/activate
studio serve
```

`bootstrap.sh` installs Homebrew dependencies, the Python/audio/image/LTX
environments, the studio UI and renderer, and optionally the model weights. It is
idempotent; re-running it only fills in what is missing.

### Manual setup

#### 1. Python + orchestration

```bash
git clone https://github.com/xkit-labs-team/local-video-content-generation-system.git
cd local-video-content-generation-system

uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e .

cp .env.example .env                 # add keys
```

#### 2. Renderer + studio UI

```bash
cd renderer && npm install && cd ..
cd web && npm install && npm run build && cd ..
```

The first Remotion render downloads a headless Chrome build (~150 MB).

#### 3. Local model environments

Each model stack lives in its own venv so weights and framework versions cannot
collide, and so the orchestrator never imports `mlx` or `torch` itself.

<details>
<summary><b>Voice + timing (Kokoro + Whisper)</b></summary>

```bash
uv venv --python 3.12 .venv-audio
uv pip install --python .venv-audio/bin/python mlx-audio "misaki[en]" huggingface_hub

# spaCy English model used by Kokoro's text front-end
uv pip install --python .venv-audio/bin/python \
  "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"

python scripts/fetch_model.py mlx-community/Kokoro-82M-8bit models/Kokoro-82M-8bit
python scripts/fetch_model.py mlx-community/whisper-large-v3-turbo-asr-fp16 models/whisper-large-v3-turbo
```

</details>

<details>
<summary><b>Images (FLUX.2 klein 9B, 4B fallback)</b></summary>

```bash
uv venv --python 3.12 .venv-image
uv pip install --python .venv-image/bin/python mflux
python scripts/fetch_model.py mlx-community/flux2-klein-9b-4bit models/flux2-klein-9b-4bit
```

</details>

<details>
<summary><b>Video — LTX-2.3 image-to-video (preferred)</b></summary>

```bash
git clone --depth 1 https://github.com/dgrauet/ltx-2-mlx.git services/ltx-2-mlx
cd services/ltx-2-mlx && uv sync --all-extras && cd ../..

# 19.5 GB: distilled transformer + connector + VAE + upscalers
python scripts/fetch_model.py dgrauet/ltx-2.3-mlx-q4 models/ltx-2.3-q4 \
  "transformer-distilled.safetensors" "connector.safetensors" \
  "vae_decoder.safetensors" "vae_encoder.safetensors" "vocoder.safetensors" \
  "audio_vae.safetensors" "spatial_upscaler_x2_v1_1*" "temporal_upscaler_x2_v1_0*" "*.json"

# 8.1 GB text encoder
python scripts/fetch_model.py mlx-community/gemma-3-12b-it-4bit models/gemma-3-12b-4bit
```

LTX is conditioned on the approved still, so composition and identity hold. Use it for
wide/architectural/object shots. It warps hands and faces; keep those out of hero frames.

</details>



#### 4. Verify

```bash
studio doctor
```

```
✓ ffmpeg + ffprobe
✓ node
✓ Remotion renderer
✓ Kokoro 82M (local voice)
✓ Whisper turbo (word timing)
✓ FLUX.2 klein 9B (keyframes)
✓ LTX-2.3 I2V (hero video)   → services/ltx-2-mlx + models/ltx-2.3-q4
✓ LLM API (script quality)
✓ Research API (verified claims)
✓ Disk 101 GB free
✓ RAM 9.3 GB available
```

`studio bench` measures the real backends on your machine. `studio bench --full`
also renders a short Remotion clip.

---

## Configuration

### `.env`

```bash
# Text — OpenCode Go / Zen or any OpenAI- or Anthropic-compatible endpoint
STUDIO_LLM_BASE_URL=https://opencode.ai/zen/go/v1
STUDIO_LLM_API_KEY=
STUDIO_LLM_MODEL=gpt-5.6-luna
STUDIO_LLM_PROTOCOL=auto          # auto | openai | anthropic
STUDIO_LLM_SESSION=studio-local-01

# Research — Parallel Search
STUDIO_RESEARCH_API_KEY=
STUDIO_RESEARCH_URL=https://api.parallel.ai/v1beta/search

# Optional operations
STUDIO_TELEGRAM_TOKEN=
STUDIO_TELEGRAM_CHAT=
STUDIO_PUBLIC_URL=
STUDIO_RCLONE_REMOTE=gdrive:Reels

# Optional AI cut review (video input)
STUDIO_REVIEW_MODEL=glm-5.3-flash
# STUDIO_REVIEW_DISABLED=1
```

`.env` is gitignored. Never commit it. The LLM adapter sends
`x-opencode-session` when talking to OpenCode Go and supports both API shapes.

### Backends

`var/settings.yaml` (created on first run, editable in the UI/API):

```yaml
backends:
  llm: auto
  llm_model: gpt-5.6-luna
  research: auto
  stills: mflux          # mflux | procedural
  motion: ltx            # ltx | none
  voice: kokoro          # kokoro | say
  music: synth           # synth | acestep (not wired yet)
  align: whisper         # whisper | heuristic
render:
  width: 1080
  height: 1920
  fps: 30
  crf: 18
  concurrency: 2
```

Fallbacks are deliberate: if a model or API is unavailable, the pipeline degrades to a
working path instead of failing. `studio doctor` tells you which path you are on.

---

## How it works

### Pipeline

```
research → script → voice → align → storyboard → stills
        → [GATE A] → motion → music → sfx
        → assemble → qc → [GATE B] → master
```

| Stage | What happens | Backend |
|---|---|---|
| `research` | 8–15 sourced claims, counterpoints, angle | Parallel Search + LLM |
| `script` | 5 hook variants, 5–8 scenes, critic rewrite | LLM + deterministic fallback |
| `voice` | narration per scene | Kokoro 82M / macOS `say` |
| `align` | word-level timestamps | Whisper turbo / heuristic |
| `storyboard` | real durations, prompts, transitions, b-roll flags | orchestrator |
| `stills` | 896×1600 / 1600×896 keyframe → upscale | FLUX.2 klein 9B (4B fallback) |
| `gate_a` | human review of story + keyframes | studio UI |
| `motion` | 1 hero clip | **LTX-2.3 I2V** |
| `music` / `sfx` | score + whooshes/impacts/riser | numpy synth |
| `assemble` | mix audio, stage assets, render | Remotion |
| `qc` | automated checks + score | ffprobe/ffmpeg |
| `review` | AI editor watches the cut, writes timestamped notes | GLM-5.3 Flash / Kimi (optional) |
| `gate_b` | human review of cut + AI notes | studio UI |
| `master` | final encode + sidecars | ffmpeg |

**Timing is narration-derived.** The writer estimates words, then TTS produces real
audio, alignment produces real word times, and only then does the storyboard get
durations. The LLM never gets to decide how long a scene is.

**Long scenes get a second visual.** Any scene ≥ 6.2 s receives a b-roll keyframe; the
renderer cuts to it at ~52% of the scene. This keeps the visual cut rate under ~3 s
even when the narration is slower.

**Stages are idempotent.** Each stage records artifacts and is skipped if its output
still exists. A crash, reboot or `Ctrl-C` resumes from the last completed stage.
Revising a scope deletes only that scope and everything downstream.

### Gates

- **Gate A** — hook, script, storyboard, keyframes, research. Cheap to change.
- **Gate B** — the rendered cut, QC report, scene list. Approving exports the master.

Both gates are enforced by the runner; the master cannot render before Gate B.

### Revision

```bash
studio revise <project> --scope script --feedback "sharper hook"
studio revise <project> --scope scene:scene_04 --feedback "wider, warmer light"
studio revise <project> --scope voice --feedback "slower"
studio revise <project> --scope music --feedback "less energy"
studio revise <project> --scope edit  --feedback "tighten the cut"
```

Scene revisions delete only that scene's stills plus the downstream render/QC/gates.

---

## Components

### Text and research

- **OpenAI-compatible** `POST {base}/chat/completions` and **Anthropic-compatible**
  `POST {base}/messages`, selected by `STUDIO_LLM_PROTOCOL`.
- Hook scoring, banned-phrase list, word budgets, and a critic pass that rewrites
  hooks under 4/5 and flags fabrication risk.
- Research claims carry source URLs; if research is unavailable the brief is marked
  `unverified` and the prompt forbids specific numbers.
- `studio bench-llm` scores candidate models on the real script task. `gpt-5.6-luna`
  won the local bake-off (89/100); free OpenCode models are listed but rate-limited.

### Voice and timing

- **Kokoro 82M 8-bit** via `mlx-audio`, 48 kHz, male narrator `am_michael`, ~26 s for a 7-scene script.
- **FLUX.2 klein 9B** is preferred for keyframes when installed; the 4B remains a
  fallback. Images are prompted as unlabelled plates (no text, labels, code or UI);
  labels and callouts are rendered by Remotion, so generated text cannot go wrong.
- **Whisper large-v3-turbo** word timestamps, ~6 s per narration track.
- macOS `say` remains as a last-resort narrator fallback.

### Images

- **FLUX.2 klein 9B 4-bit** via `mflux`: 1600×896 landscape / 896×1600 vertical, 8 steps, then a short
  Lanczos + unsharp pass to 1080×1920. ~35–45 s per still, < 6 GB peak.
- Upscaled to 1080×1920 with Lanczos.
- Prompt template per channel: palette, lighting, lens language, motifs, no text/logos.
- Procedural fallback (Pillow) keeps the pipeline testable without weights.

### Video

- **LTX-2.3 q4 image-to-video** is the default hero backend. It conditions on the
  approved still, so the composition survives the cut.
- **One hero clip per reel by default** (`defaults.hero_shots`); everything else is
  sharp stills + designed camera motion.
- 121 frames at 24 fps, 704×1280, then loop/trim to the scene duration and upscale.
- Measured here: **~10 min per 5 s LTX clip**, ~15.6 GB peak, zero swaps.
- **`--hero-safe`** forces hero scenes into wide architecture/landscape motifs with
  no people, hands, faces or crowds. It also makes the writer use the channel's
  `hero_motifs` and the storyboard swap any unsafe visual for a safe motif.
  Use it for every LTX reel: LTX handles buildings, landscapes and objects well,
  but warps hands and faces.
- LTX I2V prompts are engineered as one continuous 4–8 sentence paragraph:
  shot, atmosphere, a single present-tense camera move with an end state, subtle
  light/dust motion, and a stable hold. The prompt describes what changes; the
  still already defines what is in frame.
- With no LTX install, the motion stage logs a warning and uses stills.
- FastMetal/Wan was removed on 2026-11-07 to free 18.4 GB; LTX is the only
  video backend.
- LTX-2.5 q4 was probed on 24 GB: same speed, more colour-stable, but slightly
  softer than 2.3. 2.3 remains the default; details in `docs/STATUS.md`.

### Edit and audio

- **Remotion** composition: 1080×1920, 30 fps, authored caption per scene with
  word-synced highlighting, progress bar, beat labels, grain, vignette, safe areas.
- **ffmpeg** mix: narration + a tonal score at a constant low level, minimal SFX,
  high-pass 65 Hz / low-pass 16 kHz, loudnorm to −16 LUFS / −1.5 dBTP, AAC 192k/48 kHz.
- The score has **no broadband noise bed**. The old filtered-white-noise “air” layer
  and noise ambience were removed; quiet passages are silent, not hissy.
- Kokoro output gets a gentle 70 Hz high-pass and 2:1 compressor before mixing.
- Remotion renders at **CRF 14**; the master is a **stream copy**, not a second encode.
- Output sidecars: cover, SRT, caption, hashtags, manifest.

### Orchestration

- FastAPI + SQLite (WAL). One process, one GPU job at a time.
- Every model call is a subprocess with file-backed logs, stdin closed, a timeout, and
  a memory gate. Weights are released when the process exits.
- `launchd` daemon + `caffeinate` for unattended operation; optional 01:00 nightly queue.
- Optional HTTP Basic auth for Tailscale/remote access.
- Stage timing telemetry via `studio stats
studio calendar --channel tech-ai --days 7
studio perf import metrics.csv
studio perf learn` and `/api/telemetry`.
- Optional Telegram approval cards and rclone export.

---

## The studio UI

`studio serve --port 8787` → <http://127.0.0.1:8787>

- **Dashboard** — running, needs-review, ready; per-channel filters; thumbnails.
- **New reel** — channel, idea, template, target length, AI hero-clip count,
  hero-safe framing, “Suggest ideas”.
- **Project** — stage rail with per-stage timers, total production time, live event log,
  progress and current-stage message. The **Content** tab shows the promise, tension,
  hook variants, retention map, content score and shot plan.
- **Gate A** — hook variants with scores, script, storyboard, keyframes, research claims.
- **Gate B** — video player, QC checks, an **AI review** tab with timestamped
  editor notes, scene list with per-scene regeneration.
- **Delivery** — master video, download, caption/hashtags, files, review history.
- **Hook lab** — render the top three hooks as 3-second test clips against the approved
  first frame, with the real channel voice.
- **Calendar** — week-grid view of the plan with dated columns, formats and hooks;
  create drafts without rendering.
- **New channel** — create a channel bundle from an existing channel, then edit its
  niche, audience, positioning, tone and palette.
- **Performance** — import platform metrics and compare formats, hooks, lengths and
  caption modes.
- **Settings** — automation toggles (off by default), model install/readiness, stage
  timings and remote-access instructions.
- **Mobile** — responsive layout with a bottom nav.

![Calendar week grid](docs/screenshots/calendar-grid.jpg)

![New channel configuration](docs/screenshots/new-channel.jpg)

![Long-form documentary pilot](docs/screenshots/documentary.jpg)

![Content plan and hook lab](docs/screenshots/content-plan.jpg)

![Settings and model installation](docs/screenshots/settings.jpg)

The UI polls `/api/projects/:id` every 1.5 s and the event log every 2 s. There is no
websocket dependency. Stage timers update live during a run.

---

## Commands

```bash
studio doctor
studio bench [--full] [--no-images]
studio bench-llm [--models m1,m2] [--apply]

studio ideas --channel tech-ai --n 6
studio batch --channel tech-ai --count 3 [--queue] [--hero-safe]
studio new --channel tech-ai --idea "Why Nvidia dominates AI infrastructure" \
            [--template contrarian] [--seconds 28] [--hero-safe] [--no-start]
studio run <project>
studio status [<project>]
studio stats
studio calendar --channel tech-ai --days 7
studio perf import metrics.csv
studio perf learn
studio approve <project> --gate a|b [--feedback "..."]
studio reject  <project> --gate a|b --feedback "..."
studio revise  <project> --scope script|storyboard|scene:<id>|still:<id>|voice|music|edit|master

studio serve [--host 0.0.0.0] [--port 8787] [--reload]
studio daemon
studio channel list|show|new
```

Frontend dev: `cd web && npm run dev` (Vite proxies `/api` to `:8787`).

---

## Channels

A channel is a directory of configuration, not code:

```
channels/<slug>/
  channel.yaml     niche, positioning, audience, tone, defaults, autonomy, cadence
  brand.yaml       palette, handle, fonts, visual style, motifs, safe areas, grade
  voice.yaml       backend, voice, model, rate, gap
  domain.yaml      sources, claim rules, vocabulary, hashtags, compliance, rubric
  templates/       optional channel-local template overrides
  hooks.json       optional hook bank
  lessons.md       optional performance notes
```

Create one by cloning a working channel:

```bash
studio channel new ai-health --source tech-ai --name "The Signal" --niche health
```

The engine contains no `if niche == ...` branches. Templates are shared JSON with
per-channel overrides. Two examples ship in the repo: `tech-ai` and `money`.

---

## Remote operation

Install the daemon and optional nightly queue:

```bash
./scripts/install-daemon.sh 8787
./scripts/install-nightly.sh          # queues at 01:00, counts from cadence.per_night
```

The daemon runs `caffeinate -s` + `studio serve`, restarts on failure, and logs to
`var/logs/studio.log`. The nightly job only enqueues work; the daemon renders it.

Before exposing the UI beyond localhost, set HTTP Basic auth in `.env`:

```bash
STUDIO_WEB_USER=studio
STUDIO_WEB_PASSWORD=choose-a-long-password
STUDIO_PUBLIC_URL=https://your-machine.your-tailnet.ts.net
```

Then use Tailscale:

```bash
brew install tailscale
tailscale up
tailscale serve --bg 8787
```

The UI and every `/api` route are protected when both auth variables are set. Without
them the server remains open and should stay bound to `127.0.0.1`.

Stage timing telemetry is available from `studio stats
studio calendar --channel tech-ai --days 7
studio perf import metrics.csv
studio perf learn` or `GET /api/telemetry`.
Telegram approval cards and rclone export remain optional; neither is required for
remote operation.

---

## Quality controls

### Script

- Banned corporate filler (“game-changer”, “delve”, “in today's fast-paced world”…).
- Required: a concrete claim, a mechanism, a tension pivot, a payoff.
- Hook rubric and critic rewrite under 4/5.
- No unsourced statistics. Unverified briefs stay qualitative.

### Video

- 1080×1920, 30 fps, H.264 + AAC.
- Stills generated at 896×1600, **deep focus / crisper detail** by default, sharpened
  once on upscale; AI clips sharpened on upscale.
- No channel handle or scene counter is burned into the video. The frame is clean
  footage + captions; the only end-card text is a short CTA.
- Captions visible 100% of runtime, 2–4 words per card, inside safe areas
  (top 220 px, bottom 320 px).
- Authored caption per scene with word-level highlight; not arbitrary word chunks.
- Cut or camera change every ~1.5–3 s; b-roll split for long scenes.
- First frame carries the hook; final scene is a CTA.

### Audio

- Narration −16 LUFS integrated, true peak ≤ −1.5 dBTP.
- Music ducked under voice with a sidechain compressor.
- SFX on the hook, scene cuts, payoff and final riser.

### QC report

| Check | Fail condition |
|---|---|
| Aspect / fps | not 1080×1920 / 30 fps |
| Codec | not H.264 + AAC |
| Duration | > 1 s drift from the edit |
| Black frames | > 0.35 s dead segment |
| Loudness | outside −18.5…−13 LUFS |
| True peak | > −1 dBTP |
| Loop | SSIM < 0.72 |
| Pacing | visual cut > 6.5 s |
| Captions | any scene without words |
| Safe area | configured safe area missing |
| Scene detail | a non-CTA scene is < 55% of median sharpness |
| Colour strobing | intra-shot mean-RGB jump > 35/255 |
| Audio cuts | > 4 dB narration-level jump between scenes (falls back to a gap-aware mix check) |

A passing report is required before the master in the default flow; warnings are shown
at Gate B.

---

## Repository layout

```
studio/                 Python package (daemon, pipeline, API, CLI)
  config.py             settings, .env, channels, templates
  db.py                 SQLite schema, WAL, queries
  schemas.py            Pydantic contracts
  llm.py                OpenAI + Anthropic adapter
  research.py           Parallel Search + honest offline fallback
  writer.py             script writer, hook scoring, critic
  art.py                procedural stills (fallback)
  local_models.py       Kokoro / Whisper / FLUX / LTX subprocess adapters
  voice.py              macOS `say` backend
  align.py              heuristic word timing
  audio.py              score, SFX, ducked mix, master
  render.py             Remotion staging + render
  qc.py                 ffprobe/ffmpeg checks
  pipeline.py           stages, runner, gates, revision
  notify.py             Telegram + rclone
  api.py                FastAPI app
  cli.py                `studio`
web/                    Vite + React studio
renderer/               Remotion composition
worker/                 heavy subprocess entry points
channels/               channel configs
templates/              shared format templates
scripts/                fetch_model.py, install-daemon.sh
docs/                   STATUS, screenshots
tests/                  pytest
projects/               generated reels (gitignored)
models/                 weights (gitignored)
var/                    sqlite, logs, settings, bench (gitignored)
services/               external checkouts (gitignored)
```

---

## Restrictions and known limits

### Hardware and memory

- **24 GB is the real constraint.** Only one diffusion/model job runs at a time.
- FLUX peaks around 3.6 GB MLX / ~5 GB RSS at 704×1248. Do not raise resolution
  blindly; upscale after generation.
  It is listed at 16 GB+, but 24 GB is the realistic floor for comfortable runs.
- Video generation is minutes per clip, not interactive. This is an overnight batch
  system. A 45 s reel is ~6–10 minutes of compute; plan 4–6 reels per night.

### Content and quality

- A full 45 s diffusion-video reel is **not** practical here. Use 1–3 hero clips.
- Character consistency is not solved. The current approach is art direction:
  limited cast, silhouettes/hands/objects, one grade, recurring motifs.
- The writer can still produce a long scene; the word budget and b-roll split reduce
  the problem but do not eliminate it.
- Loop SSIM is often ~0.72 because the final scene does not echo frame one. A branded
  end card is the planned fix.

### Scope

- No auto-publishing. Export + manual upload (or rclone to Drive).
- No analytics ingest / hook bandit yet.
- No fine-tuning or LoRA training.
- Music is synthesized, not ACE-Step. SFX is synthesized, not a licensed library.
- T2V clips are short (5 s) and not image-conditioned, so hero shots must be wide and
  atmospheric. Macro prompts can produce hands or colour flicker; the pipeline now
  forces `video_motifs`, but this is still the least predictable stage.
- Telegram and rclone are optional and code-complete; they need real credentials to verify.

### Network and secrets

- Text and research are remote APIs. Without them the fallback is deterministic and
  **unverified** — it will not invent numbers, but it is not researched journalism.
- Single-stream Hugging Face downloads are often throttled. Use
  `scripts/fetch_model.py` (aria2, 16 connections, hash verification), not `hf download`.
- Keep `.env` out of git. Set `STUDIO_WEB_USER`/`STUDIO_WEB_PASSWORD` before exposing
  the API beyond localhost; the default bind is `127.0.0.1`.

### Platform

- macOS + Apple Silicon only (MLX, `say`, `pmset`, `vm_stat`).
- Linux/Windows are not supported without replacing the local model adapters.
- Closed-lid sleep still needs `sudo pmset disablesleep 1`; the launchd agent uses
  `caffeinate -s` but cannot override every sleep path.

---

## Licensing and disclosure

Check before monetising a channel:

| Component | License |
|---|---|
| FLUX.2 klein 9B | Apache-2.0 |
| Kokoro 82M | Apache-2.0 |
| Whisper | MIT |
| Remotion | Free for individuals and teams ≤ 3; company licence above that |
| Qwen / Llama / other LLMs via API | provider terms |
| Music/SFX | synthesized here; check any library you add |

Publishing realistic synthetic media triggers platform disclosure rules on Instagram
and YouTube. The pipeline records `disclosure: ai_generated` in the channel config and
the manifest; use it.

This repository does not include a root `LICENSE` file. Add one before distributing
the code.

---

## Testing

```bash
source .venv/bin/activate
pytest
```

18 tests cover channel loading, deterministic scripts, content planning/scoring, word timing,
job/revision lifecycle, storyboard round-trip, API health/channels, project
create/review/revise, optional Basic auth, path traversal, caption overlap,
critical QC gating and adaptive LTX frame sizing.

Frontend and renderer type-check:

```bash
cd web && npm run build
cd renderer && npx tsc --noEmit
```

---

## Status

Measured on an M4 Pro / 24 GB:

| Stage | Time |
|---|---|
| research | 11 s |
| script (LLM + critic) | 26 s |
| voice (Kokoro, 7 scenes) | 26 s |
| align (Whisper) | 6 s |
| from stills (12 × FLUX) | 279 s |
| from motion (1 × LTX I2V, 121 frames) | ~600 s |
| from edit (Remotion) | 45 s |
| from master | 7 s |
| **47 s tech-ai reel total** | **~8.9 min** |
| **36.6 s money reel total** | **~7.5 min** |

Without hero clips the same reel is ~6.5 min. A 30 s reel with two hero clips is
roughly 7–8 min on this machine.

Real masters from this repo (media is gitignored; the three newest are above):

- **tech-ai / contrarian** — 47.3 s, 47 MB, 1 legacy FastMetal hero clip, QC 95, 12 min.
- **money / mechanism** — 36.6 s, 35 MB, 1 hero clip, McKinsey + RevenueCat sourced
  claims, QC 95, 11 min.
- **tech-ai / mechanism** — "Why AI data centers are moving to the desert", 42.0 s,
  70 MB, **1 LTX I2V hero clip**, QC 95, ~30 min for the first LTX run.
- **money / mechanism** — "Private credit isn’t replacing banks — it’s changing who
  funds the loan", 39.9 s, 47 MB, hero-safe marble-lobby LTX shot, QC 90.
- **tech-ai / contrarian** — "More tools can make an AI agent worse", 40.0 s, 44 MB,
  hero-safe data-center LTX shot, QC 100.
- **tech-ai / mechanism** — "AI did not remove the bottleneck. It moved it",
  39.6 s, 39 MB, hero-safe data-center LTX shot, QC 100.

See [`docs/STATUS.md`](docs/STATUS.md) for model state, open work and exact blockers.

---

## Troubleshooting

### `prefill_cap_refused` / “cell is at capacity”

Upstream admission control at the **prefill** stage: the serving cell for that model is
full and refused the request before generating. It is transient and unrelated to your
quota. The client now backs off 30 s, 60 s, then 120 s (with jitter) for this error.

If it repeats, reduce prefill pressure:

- do not upload a full 47 s video in one request — send 15 s windows;
- compress review copies to 540×960, 24 fps, CRF 28 (~2 MB for 47 s);
- prefer `glm-5.3-flash` for long-video review (smaller/serving-friendly) and keep
  `kimi-k3.1-pro` for the final pass;
- avoid parallel video reviews; one at a time.

Do not confuse it with `FreeUsageLimitError` (billing) or HTTP 400 (prompt too long).

## Acknowledgements

Apple MLX, MLX Audio, mflux, FLUX.2, LTX-2.3, Kokoro, Whisper,
Remotion, FastAPI and FFmpeg.
