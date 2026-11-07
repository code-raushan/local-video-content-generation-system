# STATUS — build & test log

Last updated: 2026-11-06

## Verified on this machine (M4 Pro, 24 GB)

| Component | Model | Result |
|---|---|---|
| Script | `gpt-5.6-luna` via OpenCode Go | 89/100 on the script benchmark |
| Critic | `gpt-5.6-luna` | rewrites hooks under 4/5, flags fabrication risk |
| Research | Parallel Search | 8 sources, 6 sourced claims, real URLs |
| Voice | Kokoro 82M 8-bit (MLX) | 48 kHz, 7 scenes in **26 s** |
| Timing | Whisper large-v3-turbo (MLX) | word timestamps, **6 s** |
| Keyframes | FLUX.2 klein 4B 4-bit | **22.7 s** per 704×1248 still, 3.6 GB peak MLX |
| Video | LTX-2.3 q4 I2V | 33 frames **170 s**, 121 frames **~570 s**, ~15.6 GB peak, 0 swaps |
| Video fallback | FastMetal-5B (Wan 2.2) | **73–81 s** per 121-frame 5 s clip, ~19.3 GB peak |
| Edit | Remotion + ffmpeg | 47 s reel rendered at CRF 14, master is a stream copy |
| AI review | GLM-5.3 Flash | timestamped cut notes + 3 fixes at Gate B |
| Master | ffmpeg | H.264/AAC, −15.3 LUFS, −1.2 dBTP, 23 MB |
| QC | local checks | **95/100** on the hero-clip cut |

**End-to-end results**

| Reel | Channel / template | Length | Stage total | QC | Output |
|---|---|---|---|---|---|
| "Nvidia's Real AI Moat" | tech-ai / contrarian | 47.3 s | **12 min** | 95 | 47 MB master, 1 hero clip |
| "Subscriptions did not win because they were cheaper" | money / mechanism | 36.6 s | **11 min** | 95 | 35 MB master, 1 hero clip, sourced McKinsey/RevenueCat claims |
| "Why AI data centers are moving to the desert" | tech-ai / mechanism | 42.0 s | **~30 min** (LTX retries) | 95 | 70 MB master, 1 LTX I2V hero clip |

Projects: `projects/20261105-why-nvidia-dominates-ai-infrastructure-c738/`,
`projects/20261106-why-on-prem-software-quietly-loses-to-su-9041/`

## Stage timings (hero-clip run)

```
research    11 s
script      26 s
voice       26 s   (Kokoro, 7 scenes)
align        6 s   (Whisper)
storyboard   0 s
stills     279 s   (12 FLUX keyframes)
motion     132 s   (2 FastMetal clips, 121 frames each)
music/sfx    0 s
assemble    45 s   (Remotion)
qc           2 s
master       7 s
```

~12 min of compute per reel at the new quality profile. Memory gate plus Remotion
concurrency 1 keep the 24 GB ceiling safe.

## FastMetal details

- Weights: 19.5 GB, all files sha256-verified against the Hugging Face manifest.
- 33-frame probe: **93 s**, 11.6 GB RSS, 14.3 GB peak footprint.
- 121-frame clip: **73–81 s**, 3.5 GB RSS, 19.3 GB peak footprint, 0 swaps.
- Generated clips are now checked for colour flicker; up to 3 seeds are tried and the
  most stable take is kept (`colour_jump <= 18/255`).
- Memory ceiling: full-spatial 121 frames at 704×1280 exceeded 24 GB and was killed.
  `--fast-spatial` (half-res denoise/decode) is the working path.
- Prompt sensitivity is real. A macro close-up prompt hallucinated a hand and
  strobed blue/red. Wide, empty, environmental prompts are stable. The storyboard now
  assigns a `video_prompt` from channel `video_motifs`; hero scenes use those.
- LTX I2V is now the default: it preserves the approved still's composition. It
  animates wide/architectural shots well and **warps hands/faces**, so hero frames
  must avoid people and body parts.
- LTX 121-frame takes ~9.5 min and up to two seeds are tried. Set `hero_shots: 1`.

## Screenshots

- `docs/screenshots/dashboard.jpg`
- `docs/screenshots/new-reel.jpg`
- `docs/screenshots/gate-a.jpg`
- `docs/screenshots/gate-b.jpg`
- `docs/screenshots/delivery.jpg`
- `docs/screenshots/mobile.jpg`
- `docs/screenshots/reel.jpg` — contact sheet of the hero-clip cut
- `docs/screenshots/ltx-desert.jpg` — LTX-2.3 I2V hero clip in the new desert reel

## What is still open

1. **Loop score** — 0.63–0.70 SSIM; the final scene does not echo the opening frame.
   A branded end card that crossfades to frame one would fix it.
2. **Soft AI clips** — full-spatial 121 frames exceeds 24 GB, so FastMetal runs
   `--fast-spatial`. It is sharper than before but still softer than FLUX stills.
   A dedicated upscaler or LTX image-to-video is the next step.
3. **Soft-scene auto-repair** — QC flags low-detail scenes, but regeneration is still
   a manual `--scope still:<id>` call.
2. **Pacing** — QC passes because b-roll splits long scenes, but a 8 s narration still
   means a single caption sits for 8 s. Word budget + critic help; scene splitting
   would be better.
3. **Remote verification** — launchd/Telegram/rclone code exists; needs a bot token
   and `rclone config` to test end to end.
4. **Analytics loop** — no IG/YouTube ingest or hook/template bandit yet.
5. **Colour-flicker QC** — the strobe was caught by eye, not by the automated report.
   A per-frame hue-variance check would make this a hard gate.
6. **Image-to-video** — done with LTX-2.3 q4 + Gemma 3 12B. Deep-focus FLUX prompts
   are now the default. Remaining: avoid hands/faces in hero frames and shorten the
   LTX retry loop.
7. **Provider capacity** — `prefill_cap_refused` is upstream admission control; the
   LLM client backs off 30/60/120 s and video reviews should use 15 s windows.
