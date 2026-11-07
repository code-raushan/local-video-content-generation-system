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
- [x] FastMetal-5B video backend — weights verified, 2 hero clips rendered
- [x] LTX-2.3 image-to-video backend (q4 + Gemma 3 12B, 1 hero clip)
- [ ] ACE-Step music backend
- [x] memory gates + Remotion concurrency 1; LTX low-RAM peaks at 15.6 GB

**Verified:** 19.5 GB downloaded and sha256-checked. 121-frame clips take 73–81 s at
~19.3 GB peak, zero swaps. Full-spatial 121-frame runs exceed 24 GB; `--fast-spatial`
is the working path.

---

## P6 — Quality hardening — `[x]`

- [x] 896×1600 FLUX stills + Lanczos/unsharp upscale
- [x] AI clips sharpened on upscale (`unsharp + cas`)
- [x] Remotion CRF 14; master is a stream copy, no second encode
- [x] Minimal SFX profile: ambience bed + soft hook impact, no whoosh per cut
- [x] Narration clip fades + longer inter-scene gaps
- [x] Automatic 3-seed colour-stability retry for generated clips
- [x] QC: sharpness, intra-shot colour flicker, audio boundary jumps
- [x] Per-channel `video_motifs` (money no longer uses data-center hero shots)
- [x] 85% still sharpening + one hero clip to remove the softest shot
- [x] Loop end card crossfades back to the opening frame

**Result:** both benchmark reels pass; money 95/100, tech-ai 90/100; colour jumps
7–9/255, audio jumps ≤ 4.8 dB, masters 41–52 MB.

## Next actions

1. Add an end card that crossfades to the first frame (loop SSIM > 0.85).
2. Auto-regenerate soft scenes (QC flags them; the fix is manual `still:<id>`).
3. LTX-2.3 image-to-video for composition-consistent hero shots.
4. Verify Telegram; wire analytics and a hook/template bandit.
5. Cross-channel fairness in the nightly batch.
