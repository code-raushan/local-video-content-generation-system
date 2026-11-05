# Local Reels Studio

Turn one idea into a finished vertical video — locally, with two human review gates.

- **Text**: OpenCode Go (`gpt-5.6-luna` won the script benchmark) or a deterministic fallback
- **Research**: Parallel Search with real source URLs (optional)
- **Voice**: Kokoro 82M 8-bit via `mlx-audio` (48 kHz)
- **Timing**: Whisper large-v3-turbo word timestamps
- **Images**: FLUX.2 klein 4B 4-bit via `mflux`
- **Motion**: FastMetal-5B (Wan 2.2 TI2V) for 1–2 hero shots; the rest is designed
  camera motion in Remotion
- **Edit**: Remotion (React) + FFmpeg
- **UI**: React studio, served by FastAPI

![Studio dashboard](docs/screenshots/dashboard.jpg)

| Gate A — story | Gate B — cut | Delivered |
|---|---|---|
| ![Gate A](docs/screenshots/gate-a.jpg) | ![Gate B](docs/screenshots/gate-b.jpg) | ![Delivery](docs/screenshots/delivery.jpg) |

A real 47 s output from this repo (FLUX keyframes, Kokoro narration, Whisper timing,
Remotion edit):

![Result](docs/screenshots/reel.jpg)

> FastMetal weights are a 19.5 GB download. Until they are present, the motion stage
> uses designed camera moves on the keyframes; `studio doctor` reports the exact state.

## Quick start

```bash
# 1. Python environment
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e .

# 2. Renderer + UI
cd renderer && npm install && cd ..
cd web && npm install && npm run build && cd ..

# 3. Local model environments (one venv per backend)
uv venv --python 3.12 .venv-audio
uv pip install --python .venv-audio/bin/python mlx-audio "misaki[en]" huggingface_hub
.venv-audio/bin/python -m spacy download en_core_web_sm   # or the 3.8 wheel
python scripts/fetch_model.py mlx-community/Kokoro-82M-8bit models/Kokoro-82M-8bit
python scripts/fetch_model.py mlx-community/whisper-large-v3-turbo-asr-fp16 models/whisper-large-v3-turbo

uv venv --python 3.12 .venv-image
uv pip install --python .venv-image/bin/python mflux
python scripts/fetch_model.py mlx-community/flux2-klein-4b-4bit models/flux2-klein-4b-4bit

git clone --depth 1 https://github.com/hao-ai-lab/FastVideo.git services/FastVideo
uv venv --python 3.12 .venv-video
uv pip install --python .venv-video/bin/python -e "services/FastVideo[mlx]"
python scripts/fetch_model.py FastVideo/FastMetal-5B-QAD models/FastMetal-5B-QAD

# 4. Configure
cp .env.example .env   # add your OpenCode Go key, Parallel key (optional)
studio doctor
studio bench

# 5. Run
studio serve --port 8787          # http://127.0.0.1:8787
studio new --channel tech-ai --idea "Why Nvidia dominates AI infrastructure"
studio run <project-id>
```

`scripts/fetch_model.py` uses `aria2c -x16`; single-stream HF downloads are throttled
on many networks and 4.6 GB otherwise takes hours.

## Two gates

- **Gate A** — idea, hook variants, script, storyboard, keyframes. Cheap to change.
- **Gate B** — the rendered cut + QC. Approving exports the master.

Request changes with a note, or regenerate a single scene from the Scenes tab.

## Local models, one at a time

Every model runs in its own subprocess and exits after the job, so 24 GB is enough:

| Stage | Peak | Notes |
|---|---|---|
| Kokoro 82M | < 2 GB | 48 kHz, ~1× realtime |
| Whisper turbo | ~2 GB | word timestamps |
| FLUX.2 klein 4B | ~10–12 GB @ 704×1248 | upscaled to 1080×1920 |
| FastMetal 5B | ~10 GB | 121 frames @ 24 fps, 3-step DMD |
| Remotion + ffmpeg | CPU / 3 GB | runs after diffusion |

## Channels are data

`channels/<slug>/` holds `channel.yaml`, `brand.yaml`, `voice.yaml`, `domain.yaml`,
optional local templates, hook bank and lessons. Create one with:

```bash
studio channel new ai-health --source tech-ai --name "The Signal" --niche health
```

## Commands

```bash
studio doctor
studio bench [--full]
studio bench-llm [--models ...] [--apply]
studio ideas --channel tech-ai --n 6
studio new --channel tech-ai --idea "..." [--template contrarian] [--seconds 28]
studio run <project>
studio status [<project>]
studio approve <project> --gate a|b [--feedback "..."]
studio reject  <project> --gate a|b --feedback "..."
studio revise  <project> --scope script|storyboard|scene:<id>|voice|music|edit
studio serve [--host 0.0.0.0] [--port 8787]
studio daemon
studio channel list|show|new
```

## Remote operation

```bash
./scripts/install-daemon.sh 8787     # launchd + caffeinate
brew install tailscale && tailscale up
tailscale serve --bg 8787            # HTTPS URL for your phone
```

Optional: `STUDIO_TELEGRAM_TOKEN` + `STUDIO_TELEGRAM_CHAT` sends approval cards with the
keyframe or preview video. `STUDIO_RCLONE_REMOTE=gdrive:Reels` exports finished packages.
`STUDIO_PUBLIC_URL` adds a review link to notifications.

## Notes

- 24 GB is the constraint. Never run two diffusion jobs; the scheduler enforces this.
- Full AI-video reels are not practical here. The system uses AI video for 1–2 hero
  beats and designed motion for the rest — which is also what performs better.
- Check model licences before monetising a channel. FLUX.2 klein (Apache-2.0), Wan 2.2
  (Apache-2.0) and Remotion's free tier are safe for an individual creator.
