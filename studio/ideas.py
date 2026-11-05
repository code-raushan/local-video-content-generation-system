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
{"ideas": [{"title": str, "angle": str, "hook": str, "why_it_works": str,
            "score": 1-5, "format": str}]}

Rules:
- 6 ideas unless asked otherwise.
- No generic "X is changing everything" ideas.
- Do not invent news, numbers or quotes.
- Titles are lowercase except proper nouns.
- Hooks are one sentence, under 16 words.
- Prefer ideas where the channel's world view is visible.
"""


def generate(channel_slug: str, count: int = 6, seed_topic: str | None = None) -> list[dict[str, Any]]:
    channel = load_channel(channel_slug)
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
        "formats": list((channel.get("templates") or {}).keys()),
        "count": count,
        "seed_topic": seed_topic or "",
    }
    data = llm.json_chat(SYSTEM, json.dumps(prompt, indent=2), temperature=0.9, max_tokens=1600)
    ideas = []
    for item in data.get("ideas", [])[:count]:
        title = str(item.get("title", "")).strip()
        if not title:
            continue
        ideas.append({
            "title": title,
            "angle": str(item.get("angle", "")).strip(),
            "hook": str(item.get("hook", "")).strip(),
            "why_it_works": str(item.get("why_it_works", "")).strip(),
            "score": max(1.0, min(5.0, float(item.get("score") or 3))),
            "format": str(item.get("format") or ""),
        })
    return ideas or _fallback(channel, count)


def _fallback(channel: dict[str, Any], count: int) -> list[dict[str, Any]]:
    """Useful even without an LLM key: seeds you can edit."""
    niche = (channel.get("niche") or "business").replace("_", " ")
    seeds = [
        (f"The constraint behind {niche}", "Find the one input that cannot scale."),
        (f"Who actually pays for {niche}", "Follow the money, not the narrative."),
        (f"The part of {niche} nobody measures", "Pick the invisible metric."),
        (f"Why the obvious fix for {niche} fails", "Show the second-order effect."),
        (f"The company that got {niche} right by doing less", "Contrast a focused operator."),
        (f"What changed right before {niche} clicked", "Timing beats genius."),
    ]
    return [
        {
            "title": title,
            "angle": angle,
            "hook": f"The part of {niche} nobody puts in the headline.",
            "why_it_works": "Mechanism-first framing; no facts required to be interesting.",
            "score": 3.0,
            "format": "",
        }
        for title, angle in seeds[:count]
    ]
