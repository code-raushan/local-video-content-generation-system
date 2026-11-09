# Content system

The studio now has a content layer between research and the script. It exists because
the technical pipeline was strong but the creative decisions were implicit.

## The ContentPlan

Every project writes `content_plan.json` before `script.json`:

- `format` — the chosen format, e.g. `contrarian`, `what_if`, `myth_reality`
- `promise` — what the viewer gets by the end
- `tension` — what the obvious story misses
- `open_loop` — the question planted in the first three seconds
- `payoff` — the answer, delivered before the loop
- `loop_line` — the last line that recontextualizes the first
- `share_trigger`, `save_trigger`, `comment_prompt`
- 8–10 `hooks`, each with a spoken line, on-screen text, type and scores
- a `retention` map with what changes every few seconds
- a `shot` plan with shot size, camera move, purpose and pattern interrupt
- claim notes from the research brief

The script is written against this plan. It is not allowed to invent a different reel.

## Content score

`content_score.json` is a 0–100 quality gate, not a virality prediction:

| Dimension | Weight |
|---|---:|
| Hook | 25 |
| Promise + payoff | 20 |
| Retention shape | 20 |
| Share / save / comment triggers | 15 |
| Visual variety | 10 |
| Loop | 5 |
| Claim safety | 5 |

A score below 70 (or a hook below 5.5/10) is marked “needs work”. The UI shows the
lowest dimensions and concrete fixes. Batch production should not auto-queue weak
plans without review.

## Channels

A channel is a reusable configuration bundle, not a social login. It owns:

- niche, audience, positioning, tone and point of view
- brand palette, handle, fonts and visual motifs
- voice model and narration settings
- template/format pool and rotation weights
- cadence, autonomy and publishing settings

Channels live in `channels/<slug>/` and are discovered automatically. There is no
two-channel limit; the repository started with `tech-ai` and `money`. Create another
from **+ New channel** in the sidebar or:

```bash
studio channel new --slug my-channel --name "My Channel" --source tech-ai
```

## Formats

Shared formats live in `templates/*.json`. Channels select a pool in
`channels/<slug>/channel.yaml` under `defaults.template_pool`.

| Format | Shape |
|---|---|
| `contrarian` | Challenge the standard story, reveal the mechanism |
| `what_if` | One hypothetical, escalating consequences, constraint |
| `myth_reality` | Familiar explanation, missing constraint, better question |
| `three_mistakes` | Three quiet errors, one fix |
| `before_after` | Old playbook, moving bottleneck, new playbook |
| `pov_walkthrough` | The viewer is the operator; the obvious move is expensive |
| `case_study` | Concrete story with a turn and a lesson |
| `loop_essay` | One idea, 15 seconds, built to restart |

Duration defaults:

- punch: 15–18 s
- standard: 20–26 s
- deep: 30–35 s, only for story/case-study formats

## Hook lab

After Gate A keyframes exist, the Content tab can render the top three hooks as
**3-second test clips** against the approved first frame. Each variant uses the real
channel voice. The clips are stored in `projects/<slug>/hooks/` and registered as
`hook_variant` artifacts.

## Performance feedback

No scraping. Import metrics manually or as CSV:

```bash
studio perf import metrics.csv
studio perf baseline
studio perf learn
```

CSV columns:

```csv
project_id,platform,posted_at,views,three_sec_views,avg_watch_pct,likes,comments,shares,saves,follows
```

The Performance page also has a manual "Add a result" form, so a baseline can be entered
without preparing a CSV. `studio perf learn` groups posts by format, hook type, length and caption mode, and
reports median 3-second view rate, average watch percentage, shares per 1k, saves per 1k
and follows per 1k. Treat groups with fewer than three posts as hints, not conclusions.
