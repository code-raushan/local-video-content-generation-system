# STATUS — build & test log

Last updated: 2026-11-08

## Verified on this machine (M4 Pro, 24 GB)

| Component | Model | Result |
|---|---|---|
| Script | `gpt-5.6-luna` via OpenCode Go | 89/100 on the script benchmark |
| Critic | `gpt-5.6-luna` | rewrites hooks under 4/5, flags fabrication risk |
| Research | Parallel Search | 8 sources, 6 sourced claims, real URLs |
| Voice | Kokoro 82M 8-bit (MLX) | 48 kHz, 7 scenes in **26 s** |
| Timing | Whisper large-v3-turbo (MLX) | word timestamps, **6 s** |
| Keyframes | FLUX.2 klein 9B 4-bit | **137 s** per 1600×896 still at 8 steps; 4B fallback 68 s |
| Video | LTX-2.3 q4 I2V | 33 frames **170 s**, 121 frames **~570 s**, ~15.6 GB peak, 0 swaps |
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
motion     ~600 s  (1 LTX I2V clip, 121 frames)
music/sfx    0 s
assemble    45 s   (Remotion)
qc           2 s
master       7 s
```

~12 min of compute per reel at the new quality profile. Memory gate plus Remotion
concurrency 1 keep the 24 GB ceiling safe.

## Video backend

- **LTX-2.3 q4 I2V** is the only video backend. It is conditioned on the approved
  still, so composition survives the cut.
- 121-frame takes are ~570 s with ~15.6 GB peak and zero swaps.
- **FastMetal/Wan was removed on 2026-11-07** (18.4 GB freed). The model weights and
  `services/FastVideo` runtime are gone; the code path and `studio bench --video`
  flag were removed with them.

## LTX-2.5 q4 probe (2026-11-07)

Selective pack: **29.03 GB** downloaded and sha256-verified (27.0 GB model,
10.1 GB bundled Gemma-4 text encoder).

| Test | LTX-2.3 q4 | LTX-2.5 q4 |
|---|---:|---:|
| 33 frames, bank lobby | 170.6 s | **167.8 s** |
| 121 frames, bank lobby | 597.8 s | **578.1 s** |
| Peak memory | 15.6 GB | **16.6 GB** |
| Swaps | 0 | **0** |
| Colour jump (bank) | 3.7 | **0.6** |
| Colour jump (data center) | 1.7 | **1.2** |
| Sharpness (bank) | **18.1** | 16.3 |
| Sharpness (data center) | **8.0** | 7.3 |

**Decision: stay on LTX-2.3 q4.** 2.5 q4 is technically viable on 24 GB with
`--low-ram`, but it is slightly softer on both subjects and offers no speed gain.
Its only clear win is colour stability, and 2.3 is already comfortably inside the
QC threshold. q8 would be the plausible quality upgrade, but the selective pack is
~43 GB and too tight for 24 GB RAM.

The 2.5 pack was removed on 2026-11-07, reclaiming ~27 GB. LTX-2.3 q4 remains the
only video backend.

## Phase 7 / 9 verification (2026-11-08)

- Loop: **0.99 SSIM** on private credit, AI agents and review bottleneck.
- Caption handoff: deterministic pass, no overlapping scene windows.
- Soft-still repair: private-credit scene 04 auto-repaired **4.8 → 5.1**, final QC **100**.
- Adaptive LTX: 81 frames **381 s** vs 121 frames **576 s** for the short agent hook.
- Hard QC gate blocks critical warnings and failures before master.
- Remote auth: 401 without credentials, 200 with Basic auth.
- Telemetry: 117 completed stage jobs, exposed via `studio stats` / `/api/telemetry`.
- Nightly automation is **off by default**; the scheduled script exits unless enabled.
- Model installation is exposed in Settings → Models; installed models report Ready.
- Ten channels are configured: four Reels/Shorts, six long-form.
- Field Atlas house style is implemented in `docs/FIELD_ATLAS.md`.
- System-profile and concept-explainer long-form formats are wired.
- Pressure-hull pilot: 6 chapters, 1920×1080, 452s, QC 90, 287 MB master.
- Content layer: `content_plan.json`, content score, 12 formats, hook lab and
  performance import are implemented; see `docs/CONTENT_SYSTEM.md`.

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
- `docs/screenshots/reel-credit.jpg` — latest private-credit hook frame
- `docs/screenshots/reel-agents.jpg` — latest AI-agent hook frame
- `docs/screenshots/reel-review.jpg` — latest review-bottleneck hook frame
- `docs/screenshots/settings.jpg` — enterprise Settings: automation, models, timings
- `docs/screenshots/project-timing.jpg` — per-stage timers and production time
- `docs/screenshots/content-plan.jpg` — content plan, score, hook lab and shot plan
- `docs/screenshots/performance.jpg` — performance import baseline
- `docs/screenshots/calendar-grid.jpg` — dated week-grid planning view
- `docs/screenshots/new-channel.jpg` — channel bundle creation
- `docs/screenshots/documentary.jpg` — 1920×1080 documentary pilot
- `docs/screenshots/field-atlas.jpg` — Field Atlas cutaway plates and callouts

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
