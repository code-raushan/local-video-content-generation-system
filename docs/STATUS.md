# STATUS — build & test log

Last updated: 2026-11-05 (late)

## Verified on this machine

| Component | Model | Result |
|---|---|---|
| Script | `gpt-5.6-luna` via OpenCode Go | 89/100 on the script benchmark, real hook variants |
| Critic | `gpt-5.6-luna` | rewrites hooks under 4/5, flags fabricated stats |
| Research | Parallel Search | 8 sources, 6 sourced claims, real URLs |
| Voice | Kokoro 82M 8-bit (MLX) | 48 kHz, 7 scenes in **26 s** |
| Timing | Whisper large-v3-turbo (MLX) | word timestamps, **6 s** |
| Keyframes | FLUX.2 klein 4B 4-bit | **22.7 s** per 704×1248 still, 3.6 GB peak MLX |
| Edit | Remotion + ffmpeg | 47 s reel rendered in **39 s** |
| Master | ffmpeg | H.264/AAC, 1080×1920, −15.3 LUFS, −1.2 dBTP |
| QC | local checks | 90–95/100, loudness/loop/pacing/captions |

**End-to-end result:** a 47.3 s, 17 MB reel with 7 scenes, 12 photoreal keyframes,
authored kinetic captions, narration, score, sound design, captions file and cover.

Project: `projects/20261105-why-nvidia-dominates-ai-infrastructure-c738/`

## Stage timings (real run)

```
research    11 s
script      26 s
voice       26 s   (Kokoro, 7 scenes)
align        6 s   (Whisper)
storyboard   0 s
stills     279 s   (12 FLUX keyframes, 23 s each)
motion       0 s   (no video backend yet)
music/sfx    0 s
assemble    39 s   (Remotion)
qc           2 s
master       7 s
```

~6.5 minutes of compute for a 47 s reel. Overnight batch capacity is real.

## Model weights

| Model | Size | State |
|---|---|---|
| Kokoro 82M 8-bit | 334 MB | complete |
| Whisper large-v3-turbo | 1.6 GB | complete |
| FLUX.2 klein 4B 4-bit | 4.6 GB | complete |
| FastMetal 5B (Wan 2.2 TI2V) | 19.5 GB | **incomplete** (4.8 GB / 19.5 GB) |

FastMetal's text encoder is a 14 GB UMT5 shard set. The network throttles single
streams to ~145 KB/s; `scripts/fetch_model.py` (aria2c, 16 connections) helps but the
remaining 15 GB is an hours-long download. The adapter is wired and probes the weights;
`studio doctor` correctly reports it as missing.

## Screenshots

- `var/ui-dashboard.png` — studio overview
- `var/ui-new.png` — new reel + idea generation entry point
- `var/ui-gate-a-real.png` — Gate A with real FLUX keyframes
- `var/ui-gate-b.png` — Gate B with the rendered cut
- `var/ui-delivery.png` — finished master, caption, files
- `var/ui-mobile.png` — mobile layout
- `/tmp/flux_sheet.jpg`, `/tmp/flux_reel3.jpg` — keyframes and cut contact sheets

## What is still open

1. **Video model runtime test** — blocked on the 19.5 GB FastMetal download. The
   backend, memory gate, ffmpeg loop/trim and Remotion video path are implemented.
2. **P4 remote verification** — launchd/Telegram/rclone code is in place; needs a bot
   token and `rclone config` to verify end to end.
3. **Loop score** — 0.71 SSIM because the final scene does not echo the opening frame.
   A branded end card that crossfades to the first frame would raise it.
4. **Scene count vs target** — the writer now enforces a word budget and drops surplus
   middle beats, but long narrations can still produce 7–8 s scenes. B-roll splits
   fixed the *visual* cut rate; narration pacing is the remaining limit.

## How to see progress

```bash
studio serve --port 8787       # http://127.0.0.1:8787
studio status                  # queue table
studio status <project>        # per-stage progress
```

The UI polls every 1.5 s: stage rail, live event log, progress bar, review gates.
