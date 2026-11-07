# STATUS — build & test log

Last updated: 2026-11-07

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
| "Private credit isn't replacing banks" | money / mechanism | 39.9 s | ~12 min | 90 | 47 MB master, hero-safe marble-lobby LTX shot |
| "More tools can make an AI agent worse" | tech-ai / contrarian | 40.0 s | ~13 min | 100 | 44 MB master, hero-safe data-center LTX shot |
| "AI did not remove the bottleneck" | tech-ai / mechanism | 39.6 s | ~13 min | 100 | 39 MB master, hero-safe data-center LTX shot |

Projects: `projects/20261105-why-nvidia-dominates-ai-infrastructure-c738/`,
`projects/20261106-why-on-prem-software-quietly-loses-to-su-9041/`,
`projects/20261107-why-private-credit-is-quietly-replacing-7c74/`,
`projects/20261107-why-ai-agents-get-worse-when-you-give-th-567a/`,
`projects/20261107-why-ai-coding-tools-create-a-review-bott-5359/`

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
- LTX I2V prompts now follow Lightricks' image-to-video guidance: one continuous
  take, 4–8 present-tense sentences, a single camera move with an end state, subtle
  atmosphere/light motion, and a stable hold. The prompt describes what changes, not
  the still again.
- **`--hero-safe`** forces hero frames into channel architecture/landscape motifs,
  with no people, hands, faces or crowds. It also tells the writer to use the channel
  `hero_motifs` and makes the storyboard swap unsafe close-ups.
- **Audio is clean.** The synth score is tonal only; the old filtered-white-noise
  "air" and noise ambience were removed. Kokoro gets a 70 Hz high-pass and gentle
  compression; the mix gets 65 Hz–16 kHz cleanup and loudnorm. QC now compares
  per-scene narration stems, not silence-to-speech gaps, so it no longer reports
  false 10–29 dB "jumps".

## Screenshots

- `docs/screenshots/dashboard.jpg`
- `docs/screenshots/new-reel.jpg`
- `docs/screenshots/gate-a.jpg`
- `docs/screenshots/gate-b.jpg`
- `docs/screenshots/delivery.jpg`
- `docs/screenshots/mobile.jpg`
- `docs/screenshots/reel.jpg` — contact sheet of the hero-clip cut
- `docs/screenshots/ltx-desert.jpg` — LTX-2.3 I2V hero clip in the new desert reel
- `docs/screenshots/hero-safe-credit.jpg` — hero-safe money reel
- `docs/screenshots/hero-safe-agents.jpg` — hero-safe AI-agent reel
- `docs/screenshots/hero-safe-review.jpg` — hero-safe review-bottleneck reel

## What is still open

1. **Loop score** — 0.68–0.79 SSIM; the final scene does not always echo the opening
   frame. A stronger end-card-to-frame-one match is the next visual fix.
2. **Soft non-hero stills** — QC flags some macro/shallow-depth-of-field scenes.
   Hero frames are now safe and sharp; non-hero scene repair is still manual
   (`--scope still:<id>`).
3. **Pacing** — long narration can leave one caption on screen too long; b-roll
   splits help, but scene-level word budgets would be better.
4. **Remote verification** — launchd/Telegram/rclone code exists; needs a bot token
   and `rclone config` to test end to end.
5. **Analytics loop** — no IG/YouTube ingest or hook/template bandit yet.
6. **LTX-2.5** — runtime supports it, but the q4 pack is gated and needs HF auth;
   not tested yet. LTX-2.3 q4 remains the working default.
7. **Provider capacity** — `prefill_cap_refused` is upstream admission control; the
   LLM client backs off 30/60/120 s and video reviews should use 15 s windows.
