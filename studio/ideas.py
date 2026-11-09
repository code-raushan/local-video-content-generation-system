"""Channel-aware idea generation. Cheap, fast, and deliberately opinionated."""
from __future__ import annotations

import json
from typing import Any

from . import llm
from .config import load_channel

SYSTEM = """You are a content strategist for a short-form video channel.
You propose specific, arguable ideas — not topics. Every idea must have a point of view
that a smart person could disagree with, and a mechanism the video can explain in 30s.

Return ONLY JSON:
{"ideas": [{"title": str, "angle": str, "promise": str, "tension": str,
            "hook": str, "hook_type": str, "why_it_works": str,
            "score": 1-5, "format": str}]}

Rules:
- 6 ideas unless asked otherwise.
- No generic "X is changing everything" ideas.
- Do not invent news, numbers or quotes.
- Titles are lowercase except proper nouns.
- Hooks are one sentence, under 16 words, concrete and speakable.
- Every idea must state one promise the viewer gets by the end, and one tension
  with the obvious story.
- Pick a format from the supplied list. Do not return a format that is not listed.
- Prefer ideas where the channel's world view is visible.
"""



LONGFORM_SYSTEM = """You are a documentary commissioner for a faceless YouTube channel.
Propose specific, researchable 12-25 minute episode ideas, not topic summaries.

Return ONLY JSON:
{"ideas": [{"title": str, "angle": str, "promise": str, "tension": str,
            "hook": str, "hook_type": str, "why_it_works": str,
            "score": 1-5, "format": "documentary"}]}

Rules:
- One clear system, event, place or everyday object per episode.
- The title should promise a concrete investigation, not a broad theme.
- The cold-open hook must land an anomaly in one sentence.
- The tension must be a real interpretive disagreement, not a generic mystery.
- Prefer topics with maps, infrastructure, archives, machines or period interiors.
- No fabricated numbers, dates, quotes or named claims.
- Return the requested count only.
"""

def generate(channel_slug: str, count: int = 6, seed_topic: str | None = None) -> list[dict[str, Any]]:
    channel = load_channel(channel_slug)
    longform = str((channel.get("content") or {}).get("mode") or "").lower() == "longform"
    if not llm.available():
        return _fallback(channel, count)

    prompt = {
        "channel": channel.get("name"),
        "positioning": channel.get("positioning"),
        "audience": channel.get("audience"),
        "promise": channel.get("promise"),
        "tone": channel.get("tone"),
        "point_of_view": channel.get("point_of_view"),
        "banned_angles": channel.get("banned_angles"),
        "formats": channel.get("defaults", {}).get("template_pool")
        or list((channel.get("templates") or {}).keys()),
        "format_rotation": channel.get("content", {}).get("format_rotation"),
        "duration_policy": channel.get("content", {}).get("duration_policy"),
        "count": count,
        "seed_topic": seed_topic or "",
        "target_minutes": (channel.get("content") or {}).get("target_minutes"),
    }
    try:
        data = llm.json_chat(
            LONGFORM_SYSTEM if longform else SYSTEM,
            json.dumps(prompt, indent=2), temperature=0.9,
            max_tokens=3200 if longform else 1600,
        )
    except Exception:  # noqa: BLE001 - a rate limit should not kill the calendar
        return _fallback(channel, count)
    ideas = []
    for item in data.get("ideas", [])[:count]:
        title = str(item.get("title", "")).strip()
        if not title:
            continue
        allowed = channel.get("defaults", {}).get("template_pool") or []
        fmt = str(item.get("format") or "").strip()
        if longform and "documentary" in allowed:
            fmt = "documentary"
        if allowed and fmt not in allowed:
            fmt = str(allowed[0])
        ideas.append({
            "title": title,
            "angle": str(item.get("angle", "")).strip(),
            "promise": str(item.get("promise", "")).strip(),
            "tension": str(item.get("tension", "")).strip(),
            "hook": str(item.get("hook", "")).strip(),
            "hook_type": str(item.get("hook_type", "")).strip(),
            "why_it_works": str(item.get("why_it_works", "")).strip(),
            "score": max(1.0, min(5.0, float(item.get("score") or 3))),
            "format": fmt,
        })
    return ideas or _fallback(channel, count)


def _fallback(channel: dict[str, Any], count: int) -> list[dict[str, Any]]:
    """Useful even without an LLM key: seeds you can edit."""
    niche = (channel.get("niche") or "business").replace("_", " ")
    pool = channel.get("defaults", {}).get("template_pool") or ["contrarian"]
    seeds = [
        (f"The constraint behind {niche}",
         "Find the one input that cannot scale.",
         f"What actually decides {niche}?", "question"),
        (f"Who actually pays for {niche}",
         "Follow the money, not the narrative.",
         f"Who captures the value in {niche}?", "question"),
        (f"The part of {niche} nobody measures",
         "Pick the invisible metric.",
         f"The number everyone watches is the wrong one.", "statement"),
        (f"Why the obvious fix for {niche} fails",
         "Show the second-order effect.",
         f"The obvious fix is the expensive one.", "statement"),
        (f"The operator who got {niche} right by doing less",
         "Contrast a focused operator.",
         f"Doing less was the strategy.", "story"),
        (f"What changed right before {niche} clicked",
         "Timing beats genius.",
         f"The constraint moved before the market noticed.", "statement"),
        (f"The second-order effect of {niche}",
         "Follow the consequence, not the headline.",
         f"The first effect is obvious. The second one is the story.", "statement"),
        (f"The metric that predicts {niche}",
         "Find the leading indicator.",
         f"The number everyone watches is the wrong one.", "statement"),
        (f"The assumption {niche} depends on",
         "Name the hidden premise.",
         f"Everything here rests on one assumption.", "statement"),
        (f"The trade-off nobody prices into {niche}",
         "Show what the optimism leaves out.",
         f"The trade-off is real. It is just not on the slide.", "statement"),
        (f"The operator's version of {niche}",
         "Translate the strategy into a decision.",
         f"You are the one who has to make this work.", "statement"),
        (f"What the best {niche} teams stop doing",
         "Subtraction beats addition.",
         f"Doing less was the strategy.", "story"),
        (f"The hidden dependency behind {niche}",
         "Find the thing everything else relies on.",
         f"One dependency explains the whole system.", "statement"),
        (f"The next bottleneck in {niche}",
         "Look where the constraint is moving.",
         f"Fix this bottleneck and the next one appears.", "statement"),
    ]
    return [
        {
            "title": title,
            "angle": angle,
            "promise": f"You will understand what actually decides {niche}.",
            "tension": "The standard explanation describes the surface.",
            "hook": hook,
            "hook_type": hook_type,
            "why_it_works": "Mechanism-first framing; no facts required to be interesting.",
            "score": 3.2,
            "format": pool[index % len(pool)],
        }
        for index, (title, angle, hook, hook_type) in enumerate(seeds[:count])
    ]
