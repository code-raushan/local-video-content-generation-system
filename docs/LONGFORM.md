# Long-form documentary mode

Long-form is a separate production path from the Shorts pipeline. It keeps the
same local-first runner, SQLite state, gates and QC, but changes the writing,
aspect ratio, visual cadence and renderer.

## What changes

| Layer | Shorts | Documentary |
|---|---|---|
| Frame | 1080×1920 | 1920×1080 |
| Script | 5–7 scenes, 20–26s | 5–8 chapters, 24–42 scenes, 8–25 min |
| Hook | 1–3s cold open | 15s cold open anchored on an anomaly |
| Visuals | one still per scene | one landscape still per chapter, plus one optional LTX cold-open hero clip |
| Captions | 2–4 word kinetic cards | chapter cards + short lower-third phrases |
| Loop | pixel-matched tail card | consequence-led ending, no loop |
| Renderer | `Reel` | `Documentary` |
| Master | 1080×1920 H.264 | 1920×1080 H.264, CRF 21 |

## Writing contract

The documentary writer returns chapters rather than a flat scene list:

```text
chapter_1  The Narrow Place
  scene 1  Open on the anomaly
  scene 2  Geography becomes leverage
  scene 3  The map hides the system
chapter_2  The Route Behind the Front
  ...
```

Each scene has 25–55 words of narration and one landscape visual idea. The
first scene is the cold open; the final chapter is the consequence, not a
subscribe CTA. Sources and the unverified flag flow from the research brief.

## Running a pilot

```bash
studio new --channel war-ledger \
  --idea "How the Strait of Hormuz became the world's most dangerous chokepoint" \
  --template documentary --seconds 600
```

Or create it from the web UI: choose a long-form channel, pick the `documentary`
template, and choose 8/12/15/18/22/25 minutes.

## Current pilot

- Project: `20261109-how-the-strait-of-hormuz-became-the-worl-cdf4`
- 24 scenes, 6 chapters, 415s (6.9 min), 1920×1080
- QC 90: aspect, duration, codec, loudness, peak, captions, safe area and audio
  continuity pass; two soft warns for the longest scene and four dense captions
- Final master: `projects/.../renders/final.mp4`

## Constraints

- One landscape still per chapter is intentional: it keeps the 24 GB machine
  practical and gives the editor a consistent visual world. Add more stills only
  when the argument needs a new visual event.
- Long-form motion is controlled by the **AI motion** switch when starting a
  project: Off / 1 hero clip / 2 hero clips. One clip is the default and goes on
  the cold open; the rest uses renderer camera motion over chapter stills.
- Long-form rendering is minutes, not seconds. Use `caffeinate` and one job at a
  time.
- Do not mix Shorts and long-form on a new channel until the format signal is
  established. The channel configs keep them separate.
