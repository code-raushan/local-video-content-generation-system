# PHASES.md — build plan & status

Legend: `[ ]` todo · `[~]` partial · `[x]` done · `[!]` blocked

Last updated: 2026-11-05

---

## P0 — Foundation & benchmarks — `[x]`

- [x] Repo scaffold, Python env, deps
- [x] `AGENTS.md`, channel config schema, template schema
- [x] `studio doctor` — ffmpeg/node/Remotion/voices/local models/disk/RAM
- [x] `studio bench` — real Kokoro, Whisper, FLUX, synth score
- [x] `studio bench-llm` — 15 models scored on the actual script task
- [x] Backend selection written to `var/settings.yaml`

**Result:** `gpt-5.6-luna` won (89/100). Kokoro 10 s/sentence incl. load, Whisper 4.9 s,
FLUX 22.7 s/still, Remotion 39 s for a 47 s reel.

## P1 — Vertical slice — `[x]`

- [x] SQLite schema + durable job runner + event log
- [x] Channel config loading (tech-ai, money)
- [x] LLM writer + deterministic fallback + critic pass
- [x] Parallel research with real URLs + `unverified` fallback
- [x] Kokoro narration + macOS `say` fallback
- [x] Whisper word alignment + heuristic fallback
- [x] FLUX.2 klein keyframes + procedural fallback
- [x] B-roll split for scenes ≥ 6.2 s
- [x] Music + SFX synthesis
- [x] Remotion: scenes, camera motion, authored kinetic captions, progress, grain
- [x] ffmpeg mix (ducked), loudness, master + sidecars (SRT, caption, hashtags, cover)
- [x] QC (format, codec, black frames, loudness, peak, loop, pacing, captions)
- [x] Pytest coverage for channels, writer, timing, jobs, API, traversal
- [x] One reel rendered end-to-end with real local media models
- [x] One hero clip per reel by default; stills carry the rest

**Result:** 47.3 s reel, 7 scenes, 12 FLUX keyframes, Kokoro voice, Whisper timing,
QC 90/100, 17 MB master.

## P2 — Studio UI & approvals — `[x]`

- [x] FastAPI: projects, jobs, artifacts, approvals, assets, events, ideas
- [x] React studio: dashboard, new reel, project view, stage rail, live log
- [x] Gate A: hook variants, script, storyboard, keyframes, research
- [x] Gate B: video player, QC report, scene regeneration
- [x] Delivery: download, caption, hashtags, files, review history
- [x] Mobile layout + bottom navigation
- [x] Error/empty states, toasts, pause/resume

## P3 — Content engine — `[~]`

- [x] Channel-aware idea generator (`studio ideas`, UI button)
- [x] Research agent with citations + claim discipline
- [x] Critic agent: scores hooks, rewrites under 4/5, flags fabrication risk
- [x] AI cut review (GLM/Kimi video input) with timestamped notes at Gate B
- [x] 5 format templates with rhythm/layer definitions
- [x] Channel onboarding (`studio channel new`)
- [x] Visual bible via per-channel `visual_style`, `visual_motifs`, `video_motifs`
- [ ] Recurring character consistency (needs image-to-video/reference conditioning)
- [ ] Rubric-driven A/B variant rendering
- [ ] Analytics ingest + per-channel lessons loop

## P4 — Remote & operations — `[~]`

- [x] `scripts/install-daemon.sh` (launchd + caffeinate + KeepAlive)
- [x] Tailscale instructions in the installer and README
- [x] Telegram gate cards (photo/video + review link)
- [x] rclone export of master + sidecars
- [x] Durable resume + failure notifications
- [ ] Verify Telegram and rclone with real credentials
- [x] `studio batch` + `scripts/nightly.sh` queue generation
- [x] Resume queued projects on API/daemon restart
- [ ] Cross-channel fairness weighting
- [ ] Analytics pull from IG/YouTube (`gdrive` export intentionally deferred)

## P5 — Real model backends — `[~]`

- [x] Kokoro 82M TTS (mlx-audio)
- [x] Whisper large-v3-turbo word timestamps
- [x] FLUX.2 klein 4B 4-bit keyframes
- [x] Subprocess isolation, file-backed logs, memory gate
- [x] FastMetal-5B backend removed (weights + runtime) after LTX proved out; 18.4 GB freed
- [x] LTX-2.3 image-to-video backend (q4 + Gemma 3 12B, 1 hero clip)
- [x] `--hero-safe` hero framing: wide architecture/landscape, no people/hands/faces
- [x] LTX I2V prompt engineering: single take, motion/atmosphere/camera paragraph
- [ ] ACE-Step music backend
- [x] LTX-2.5 q4 probe — viable on 24 GB, but 2.3 stays default (sharper, same speed)
- [x] memory gates + Remotion concurrency 1; LTX low-RAM peaks at 15.6 GB

**Verified:** 19.5 GB downloaded and sha256-checked. 121-frame clips take 73–81 s at
~19.3 GB peak, zero swaps. Full-spatial 121-frame runs exceed 24 GB; `--fast-spatial`
is the working path.

---

## P6 — Quality hardening — `[x]`

- [x] 896×1600 FLUX stills + Lanczos/unsharp upscale
- [x] AI clips sharpened on upscale (`unsharp + cas`)
- [x] Remotion CRF 14; master is a stream copy, no second encode
- [x] Minimal SFX profile: hook impact only, no whoosh per cut
- [x] Clean audio path: tonal score, no broadband noise bed, 65 Hz–16 kHz cleanup
- [x] Narration clip fades + longer inter-scene gaps
- [x] Automatic 3-seed colour-stability retry for generated clips
- [x] QC: sharpness, intra-shot colour flicker, per-scene narration continuity
- [x] Per-channel `video_motifs` (money no longer uses data-center hero shots)
- [x] 85% still sharpening + one hero clip to remove the softest shot
- [x] Loop end card crossfades back to the opening frame

**Result:** five masters pass QC; the three newest are 90/100, 100/100 and 100/100.
Colour jumps stay ≤ 4/255 and per-scene narration levels within 0.5 dB.

## Next actions

1. Add an end card that crossfades to the first frame (loop SSIM > 0.85).
2. Auto-regenerate soft scenes (QC flags them; the fix is manual `still:<id>`).
3. Probe LTX-2.5 q4 once Hugging Face access is available; compare against 2.3.
4. Verify Telegram; wire analytics and a hook/template bandit.
5. Cross-channel fairness in the nightly batch.

## P7 — Finish the cut — `[x]`

- [x] Two-pass loop render: capture frame 0, use it as the tail card
- [x] Loop SSIM 0.99 on the three newest reels (was 0.68–0.79)
- [x] Deterministic caption handoff check at scene boundaries
- [x] Auto-repair softest stills with a deep-focus FLUX retry (max 2)
- [x] Critical QC warnings/failures block the master
- [x] Adaptive LTX frame counts: 81 / 97 / 121 by scene duration

**Verified on 24 GB:** 81-frame hero clip 381 s vs 121-frame 576 s; scene 04
auto-repair 4.8 → 5.1; private-credit reel now QC 100.

## P9 — Unattended and remote — `[x]`

- [x] Optional HTTP Basic auth for remote UI/API
- [x] Stage timing telemetry (`studio stats`, `/api/telemetry`)
- [x] Cadence-based batch counts (`cadence.per_night`)
- [x] launchd daemon + `caffeinate`
- [x] Optional 01:00 nightly launchd job, guarded by the setting
- [x] Background automation off by default in Settings
- [x] Resume/retry preserves completed stages
- [x] Optional Telegram approvals (not required)

**Verified:** auth returns 401/200 correctly; nightly exits when disabled; plists pass
`plutil -lint`; telemetry returns 117 completed stage jobs; settings page saves toggles.

## P10 — Content intelligence — `[x]`

- [x] `content_plan.json` before the script: promise, tension, open loop, payoff, loop line
- [x] 8–10 scored hook variants per idea
- [x] 12-format library, channel-specific format pools and rotation weights
- [x] Content score (0–100) with issue/fix breakdown
- [x] Standard duration moved to 20–26 s; punch and deep formats added
- [x] Content tab in the project UI

## P11 — Retention craft — `[x]`

- [x] Shot plan: size, camera move, purpose, pattern interrupt
- [x] Visual variety guard for consecutive shot sizes
- [x] Punch-in pattern interrupts in the renderer
- [x] Clean caption mode: no beat label, no progress bar, 2–4 word cards
- [x] Hard cuts for the new hard-cut formats
- [x] Hook lab: top 3 hooks rendered as 3-second clips against frame 0
- [x] QC checks for hook brightness, caption density and visual events

## P13 — Performance loop — `[~]`

- [x] `performance` table and CSV import
- [x] `studio perf import|baseline|learn|list`
- [x] `GET/POST /api/performance`
- [x] Performance page with format/hook/length/caption breakdowns
- [x] Manual result entry form in the Performance page
- [ ] Real baseline from the last 10–20 published reels
- [ ] Weekly experiment review against 3-second view rate and completion

## P12 — Series and calendar — `[x]`

- [x] Series bible fields per channel: name, cold open, sign-off, recurring device
- [x] Format rotation weights in channel config
- [x] `studio calendar --channel --days` to plan without rendering
- [x] Calendar page with a dated seven-column week grid, channel and 1/2-week views
- [x] Draft creation from the calendar (`start: false`)
- [x] New-channel page with identity, editorial position, brand and source bundle
- [x] `POST /api/channels` for unlimited channel bundles
- [x] Batch format rotation guard against two identical formats in a row


## P15 — Long-form documentary foundation — `[x]`

- [x] Chaptered 24-scene documentary writer with cold open and consequence ending
- [x] 16:9 storyboard, chapter fields and landscape chapter stills
- [x] `Documentary` Remotion composition with chapter cards and lower thirds
- [x] Long-form QC: 1920×1080, duration, pacing and caption limits
- [x] Five research-backed channels: Quiet Systems, Small Bets, The War Ledger, Before It Existed, The Machine Room
- [x] 6.9-minute Hormuz pilot rendered end to end
- [ ] Full 15–25 minute production run and thumbnail package


## P16 — Field Atlas house style — `[x]`

- [x] Original plate grammar: terrain, cutaway, route and index plates
- [x] `atlas_system`, `atlas_idea` and `atlas_archive` long-form formats
- [x] Labeled callouts, survey grid and plate labels in the documentary renderer
- [x] Two plates per chapter for system/concept episodes
- [x] First Principles, Bharat Atlas and The Long Arc channels
- [x] Pressure-hull pilot: 6 chapters, 452s, QC 90, 287 MB master
