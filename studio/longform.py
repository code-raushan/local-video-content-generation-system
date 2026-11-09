"""Chaptered 16:9 documentary writing.

This is deliberately separate from the short-form writer. A 15-25 minute
documentary needs chapters, a cold open, evidence beats and a consequence-led
ending; the short-form hook/payoff/loop contract is the wrong shape.
"""
from __future__ import annotations

import json
import re
from typing import Any

from . import llm
from .schemas import (
    Brief,
    ContentPlan,
    ContentScore,
    HookVariant,
    RetentionBeat,
    ScoreDimension,
    Script,
    ScriptScene,
    ShotPlan,
)
from .writer import BANNED, caption_from, score_hook, words_per_second

SYSTEM = """You are a documentary writer and story editor for a faceless YouTube channel.
You write 12-25 minute, research-backed documentaries: concrete, visual, paced like a film,
and honest about uncertainty. You never invent numbers, dates, quotes or named claims.

Return ONLY JSON:
{
  "title": str,
  "hook": str,
  "thesis": str,
  "chapters": [
    {"title": str, "summary": str, "scenes": [
      {"beat": str, "narration": str, "caption": str, "visual": str,
       "motion_prompt": str}
    ]}
  ]
}

Rules:
- 5 to 8 chapters. Each chapter has 3 to 6 scenes. Total 24 to 42 scenes.
- Scene narration is 25-55 words. One idea per scene.
- The cold open (first scene) must land a concrete anomaly or question in the first 15 seconds.
- Every chapter must advance the argument, not just add facts.
- End with a consequence and an open question, not a generic subscribe CTA.
- Visuals are landscape 16:9 stills: maps, architecture, terrain, machines, documents,
  archival-style objects, weather, infrastructure. No close-up faces or hands.
- One visual idea per scene. Keep a consistent visual world and palette.
- Use only claims supported by the supplied sources. If the brief is unverified, stay
  qualitative and put the limitation in the scene notes.
- No "in today's fast-paced world" style filler.
"""


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _fallback(brief: Brief, channel: dict[str, Any], template: dict[str, Any],
              options: dict[str, Any]) -> Script:
    topic = brief.topic.strip().rstrip("?.")
    target = float(options.get("target_seconds") or template.get("target_seconds") or 900)
    chapters = [
        ("The anomaly", "The fact that does not fit the simple story."),
        ("The map", "Geography and distance decide what is possible."),
        ("The machine", "The infrastructure that turns intention into capacity."),
        ("The ledger", "Who pays, who waits, and who absorbs the risk."),
        ("The turn", "The moment the old arrangement becomes expensive."),
        ("The consequence", "What the new arrangement makes normal."),
    ]
    scenes: list[ScriptScene] = []
    for index, (title, summary) in enumerate(chapters, start=1):
        for beat in ("cold_open" if index == 1 else "evidence", "mechanism", "consequence"):
            scenes.append(ScriptScene(
                id=f"scene_{len(scenes) + 1:02d}",
                chapter=f"chapter_{index}",
                chapter_title=title.title(),
                beat=beat,
                narration=f"{summary} We follow the constraint through the system, one layer at a time.",
                caption=caption_from(title),
                visual="wide landscape establishing shot, empty scene, no people, editorial documentary photography",
                motion_prompt="slow push in, subtle parallax",
            ))
    words = sum(len(s.narration.split()) for s in scenes)
    return Script(
        title=topic[:1].upper() + topic[1:],
        hook=f"The simple story about {topic} is not the whole system.",
        thesis=brief.angle,
        scenes=scenes,
        word_count=words,
        estimated_seconds=round(words / words_per_second(channel, options), 1),
        generated_by="local-longform",
    )


def write_longform(brief: Brief, channel: dict[str, Any], template: dict[str, Any],
                   options: dict[str, Any]) -> Script:
    fallback = _fallback(brief, channel, template, options)
    if not llm.available() or not options.get("use_llm", True):
        return fallback
    target = float(options.get("target_seconds") or template.get("target_seconds") or 900)
    prompt = {
        "topic": brief.topic,
        "angle": brief.angle,
        "summary": brief.summary,
        "audience": channel.get("audience"),
        "positioning": channel.get("positioning"),
        "tone": channel.get("tone"),
        "point_of_view": channel.get("point_of_view"),
        "target_minutes": round(target / 60, 1),
        "target_scenes": max(24, min(42, int(round(target / 28)))),
        "verified_claims": [c.model_dump() for c in brief.usable_claims][:10],
        "unverified": not brief.verified,
        "banned_phrases": BANNED,
        "feedback": options.get("feedback") or "",
        "visual_style": channel.get("brand", {}).get("visual_style", ""),
        "motifs": channel.get("brand", {}).get("visual_motifs", []),
        "series": (channel.get("content") or {}).get("series_name", ""),
    }
    try:
        data = llm.json_chat(SYSTEM, json.dumps(prompt, indent=2), temperature=0.72,
                             max_tokens=8000)
    except Exception:  # noqa: BLE001
        return fallback

    scenes: list[ScriptScene] = []
    for chapter_index, chapter in enumerate(data.get("chapters") or [], start=1):
        if not isinstance(chapter, dict):
            continue
        title = str(chapter.get("title") or f"Chapter {chapter_index}").strip()
        for raw in chapter.get("scenes") or []:
            if not isinstance(raw, dict):
                continue
            narration = str(raw.get("narration") or "").strip()
            if not narration:
                continue
            scenes.append(ScriptScene(
                id=f"scene_{len(scenes) + 1:02d}",
                chapter=f"chapter_{chapter_index}",
                chapter_title=title,
                beat=str(raw.get("beat") or "evidence").strip(),
                narration=narration,
                caption=(" ".join(str(raw.get("caption") or "").split()[:6]).upper()
                         or caption_from(narration, max_words=6)),
                visual=str(raw.get("visual") or "").strip() or fallback.scenes[0].visual,
                visual_type="still",
                motion_prompt=str(raw.get("motion_prompt") or "slow cinematic push in"),
            ))
    if len(scenes) < 12:
        return fallback

    hook = str(data.get("hook") or scenes[0].narration).strip()
    scenes[0].narration = hook
    words = sum(len(s.narration.split()) for s in scenes)
    return Script(
        title=str(data.get("title") or brief.topic),
        hook=hook,
        hook_score=score_hook(hook, brief.topic),
        thesis=str(data.get("thesis") or brief.angle),
        scenes=scenes,
        word_count=words,
        estimated_seconds=round(words / words_per_second(channel, options), 1),
        generated_by="llm-longform",
    )


def plan_from_script(script: Script, brief: Brief, channel: dict[str, Any]) -> ContentPlan:
    chapters: list[tuple[str, int]] = []
    for scene in script.scenes:
        if not chapters or chapters[-1][0] != scene.chapter:
            chapters.append((scene.chapter, 0))
        chapters[-1] = (chapters[-1][0], chapters[-1][1] + 1)
    hooks = [HookVariant(
        text=script.hook,
        spoken=script.scenes[0].narration,
        type="cold_open",
        on_screen=caption_from(script.hook, max_words=6),
        score=script.hook_score or 4.2,
        rationale="documentary cold open",
    )]
    retention = [
        RetentionBeat(
            at=index * max(60.0, script.estimated_seconds / max(1, len(chapters))),
            purpose=scene.chapter_title or scene.chapter,
            viewer_question="What does this chapter add to the argument?",
            new_information=scene.chapter_title,
            visual_change="chapter card",
        )
        for index, (chapter, _) in enumerate(chapters)
        for scene in [next(s for s in script.scenes if s.chapter == chapter)]
    ]
    shots = [
        ShotPlan(
            scene_id=scene.id,
            shot_size="wide" if index % 3 == 0 else "medium",
            camera_move="static" if index % 4 == 0 else "push_in",
            subject=scene.visual,
            purpose=scene.beat,
            pattern_interrupt="chapter_card" if index and scene.chapter != script.scenes[index - 1].chapter else "cut",
        )
        for index, scene in enumerate(script.scenes)
    ]
    return ContentPlan(
        format="documentary",
        audience=str(channel.get("audience") or ""),
        promise=f"You will understand the system behind {brief.topic}.",
        tension="The simple story is not the whole system.",
        open_loop=script.hook,
        payoff="The consequence changes what the system makes normal.",
        loop_line="",
        share_trigger="surprise",
        save_trigger="framework",
        comment_prompt="What would you add to the ledger?",
        tone=", ".join(channel.get("tone") or []),
        hooks=hooks,
        retention=retention,
        shots=shots,
        claim_notes=list(brief.notes)[:8],
        generated_by=script.generated_by,
    )


def score_longform(script: Script, plan: ContentPlan, brief: Brief) -> ContentScore:
    chapters = len({s.chapter for s in script.scenes})
    words = [len(s.narration.split()) for s in script.scenes]
    dims = [
        ScoreDimension(id="hook", label="Cold open", score=round(min(10, (script.hook_score or 3) * 2), 1)),
        ScoreDimension(id="promise_payoff", label="Argument + payoff", score=8.0 if plan.payoff else 5.0),
        ScoreDimension(id="retention", label="Chapter pacing", score=8.5 if 5 <= chapters <= 8 and max(words) <= 55 else 6.0),
        ScoreDimension(id="triggers", label="Share / save", score=7.5),
        ScoreDimension(id="visual", label="Visual variety", score=8.0 if len(plan.shots) >= 24 else 6.0),
        ScoreDimension(id="loop", label="Ending", score=7.0 if script.scenes[-1].beat in ("ending", "consequence") else 5.5),
        ScoreDimension(id="claims", label="Claim safety", score=10.0 if brief.verified else 8.0),
    ]
    weights = {"hook": .2, "promise_payoff": .2, "retention": .2, "triggers": .15,
               "visual": .1, "loop": .05, "claims": .1}
    total = round(sum(d.score * weights.get(d.id, 0) for d in dims) * 10)
    return ContentScore(
        total=total,
        dimensions=dims,
        issues=[] if total >= 70 else ["Documentary structure needs a tighter chapter arc."],
        fixes=[] if total >= 70 else ["Cut one chapter or sharpen the turn."],
        passed=total >= 70,
        generated_by="local-structure",
    )
