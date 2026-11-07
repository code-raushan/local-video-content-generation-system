"""Script + storyboard writing.

Two paths:
  * LLM (OpenCode Go / any OpenAI-compatible endpoint) for real creative quality
  * deterministic writer that always works and never fabricates facts
"""
from __future__ import annotations

import json
import re
from typing import Any

from . import llm
from .schemas import Brief, Hook, Script, ScriptScene

BANNED = [
    "in today's fast-paced world", "game-changer", "game changer", "delve",
    "unlock the power", "harness the power", "revolutionize", "seamless",
    "unprecedented", "cutting-edge", "in the ever-evolving", "it's important to note",
    "at the end of the day", "the fact of the matter",
]


def clean_topic(topic: str) -> str:
    topic = re.sub(r"\s+", " ", topic).strip().rstrip("?.")
    return topic


def short_topic(topic: str) -> str:
    """A version that reads naturally mid-sentence."""
    t = clean_topic(topic)
    if t[:1].isupper() and not re.match(r"^[A-Z]{2,}", t):
        # Sentence-case long titles, keep acronyms and proper nouns.
        t = t[0].lower() + t[1:]
    return t


def caption_from(text: str, max_words: int = 4) -> str:
    words = [w for w in re.findall(r"[A-Za-z0-9'’\-]+", text)]
    stop = {"the", "a", "an", "is", "are", "was", "were", "of", "to", "and", "it",
            "that", "this", "you", "we", "they", "in", "on", "for", "with", "as"}
    key = [w for w in words if w.lower() not in stop]
    chosen = (key or words)[:max_words]
    return " ".join(w.upper() for w in chosen)


def score_hook(text: str, topic: str) -> float:
    words = text.split()
    score = 3.0
    if 6 <= len(words) <= 14:
        score += 0.5
    if re.search(r"\d", text):
        score += 0.3
    if text[:1].isupper():
        score += 0.1
    if any(text.lower().startswith(w) for w in
           ("almost", "every", "nobody", "the", "if", "here", "why", "what")):
        score += 0.2
    if "?" in text:
        score += 0.1
    low = text.lower()
    for phrase in BANNED:
        if phrase in low:
            score -= 1.5
    if any(w in low for w in ("wrong", "missing", "skip", "never", "actually", "stop")):
        score += 0.4
    return round(max(1.0, min(5.0, score)), 2)


def hook_candidates(topic: str, template: dict[str, Any]) -> list[Hook]:
    t = short_topic(topic)
    base = [
        f"Almost every take on {t} stops one question too early.",
        f"The story you've heard about {t} is missing the layer that matters.",
        f"{t[:1].upper() + t[1:]} looks obvious. That's the problem.",
        f"If {t} feels confusing, you're looking at the wrong layer.",
        f"Here's the version of {t} that doesn't get posted.",
    ]
    style = (template.get("hook_style") or "").lower()
    if "question" in style:
        base.insert(0, f"What if everything you believe about {t} is backwards?")
    if "number" in style:
        base.insert(0, f"One detail about {t} explains more than the entire headline.")
    hooks = [Hook(text=h, score=score_hook(h, topic)) for h in base]
    hooks.sort(key=lambda h: (-h.score, h.text))
    return hooks


# --------------------------------------------------------------------------- local

def _local_script(brief: Brief, channel: dict[str, Any], template: dict[str, Any],
                  options: dict[str, Any]) -> Script:
    topic = clean_topic(brief.topic)
    t = short_topic(topic)
    tmpl_id = template.get("id", "contrarian")
    target = float(options.get("target_seconds") or template.get("target_seconds") or 30)

    hooks = hook_candidates(topic, template)
    hook = hooks[0]

    if tmpl_id == "mechanism":
        lines = [
            ("hook", f"{t[:1].upper() + t[1:]} looks like one thing. It behaves like another.",
             "ONE THING, TWO BEHAVIOURS"),
            ("context", "The usual explanation describes the surface: who moved first, who shipped faster.",
             "THE SURFACE EXPLANATION"),
            ("step", "One layer down it's incentives, constraints, and timing.",
             "INCENTIVES, CONSTRAINTS, TIMING"),
            ("step", "Who benefits from the current arrangement, and what can't scale with it.",
             "WHAT CAN'T SCALE"),
            ("twist", "The winner is rarely the best product. It's whoever sits where the constraint bites.",
             "SIT WHERE IT BITES"),
            ("payoff", "So stop watching the leaderboard. Watch the constraint.",
             "WATCH THE CONSTRAINT"),
        ]
    elif tmpl_id == "teardown":
        lines = [
            ("hook", f"The interesting part of {t} isn't the headline. It's the structure underneath.",
             "THE STRUCTURE UNDERNEATH"),
            ("context", "From outside it looks simple: a product, a market, a margin.",
             "PRODUCT, MARKET, MARGIN"),
            ("step", "Then you separate what scales from what doesn't.",
             "WHAT SCALES, WHAT DOESN'T"),
            ("step", "Distribution compounds. Trust compounds. Most everything else gets copied.",
             "DISTRIBUTION COMPOUNDS"),
            ("twist", "Which is why the moat is never the feature in the demo.",
             "THE MOAT ISN'T THE FEATURE"),
            ("payoff", "Ask what gets harder to copy every quarter.",
             "WHAT GETS HARDER TO COPY"),
        ]
    elif tmpl_id == "story_arc":
        lines = [
            ("hook", f"Everyone remembers how {t} ended. Almost nobody remembers the turn.",
             "NOBODY REMEMBERS THE TURN"),
            ("context", "At the start, the obvious move looked like the safe one.",
             "THE SAFE MOVE"),
            ("turn", "Then a constraint tightened, and the safe move became expensive.",
             "THE CONSTRAINT TIGHTENED"),
            ("cost", "The people who adapted weren't smarter. They were positioned closer to the truth.",
             "CLOSER TO THE TRUTH"),
            ("insight", "Advantage rarely announces itself. It accumulates.",
             "ADVANTAGE ACCUMULATES"),
            ("payoff", "When the story gets told, look for the turn.",
             "LOOK FOR THE TURN"),
        ]
    elif tmpl_id == "news_reaction":
        lines = [
            ("hook", f"Most people will read the {t} headline and move on. That's a mistake.",
             "DON'T MOVE ON"),
            ("context", "On the surface it reads like a single event, easy to file away.",
             "A SINGLE EVENT"),
            ("why", "But events like this are usually a signal, not a story.",
             "A SIGNAL, NOT A STORY"),
            ("why", "They reveal which constraint just got tighter, and who feels it first.",
             "WHO FEELS IT FIRST"),
            ("twist", "The reaction will focus on the loudest detail. The implication lives elsewhere.",
             "THE LOUDEST DETAIL"),
            ("payoff", "Watch what changes next quarter, not what trends this afternoon.",
             "WATCH NEXT QUARTER"),
        ]
    else:  # contrarian
        lines = [
            ("hook", hook.text, "ONE QUESTION TOO EARLY"),
            ("context", "The usual story is neat: someone moved first, executed harder, and won.",
             "THE NEAT STORY"),
            ("step", "Look a layer down and it's incentives, constraints, and timing.",
             "INCENTIVES + CONSTRAINTS"),
            ("step", "The winner is rarely the best product. It's whoever sits where the constraint bites.",
             "SIT WHERE IT BITES"),
            ("twist", "That's why copying the playbook fails. You can copy features, not a position.",
             "FEATURES AREN'T POSITION"),
            ("payoff", "So skip the leaderboard. Ask what makes the position defensible.",
             "ASK WHAT'S DEFENSIBLE"),
        ]

    # Beat budget: trim to the requested duration at ~2.55 words/second.
    budget = max(45, int(target * 2.55))
    scenes: list[ScriptScene] = []
    used = 0
    motifs = channel.get("brand", {}).get("visual_motifs") or []
    style = channel.get("brand", {}).get("visual_style", "cinematic editorial photography")
    for index, (beat, narration, caption) in enumerate(lines):
        words = len(narration.split())
        if used + words > budget and index >= 4:
            continue
        used += words
        scenes.append(
            ScriptScene(
                id=f"scene_{index + 1:02d}",
                narration=narration,
                caption=caption,
                beat=beat,
                visual_type="still",
                visual=f"{motifs[index % len(motifs)]}, {style}" if motifs else style,
                motion_prompt="slow cinematic push in, subtle parallax, natural movement",
            )
        )

    # The local fallback cannot reason about shot safety; when the project asks
    # for a hero-safe reel, make the hook an explicit wide establishing shot.
    if options.get("hero_safe") and scenes:
        hero_motifs = (
            channel.get("brand", {}).get("hero_motifs")
            or channel.get("brand", {}).get("video_motifs")
            or []
        )
        if hero_motifs:
            scenes[0].visual = f"{hero_motifs[0]}, {style}"

    # One CTA scene, kept short so it can double as the loop.
    cta = channel.get("defaults", {}).get("cta") or "Follow for the parts the headlines skip."
    if used + len(cta.split()) <= budget + 10:
        scenes.append(
            ScriptScene(
                id=f"scene_{len(scenes) + 1:02d}",
                narration=cta,
                caption="THE PARTS THEY SKIP",
                beat="cta",
                visual="minimal end card, brand mark, dark gradient, subtle grain",
                visual_type="still",
                motion_prompt="very slow drift",
            )
        )

    word_count = sum(len(s.narration.split()) for s in scenes)
    return Script(
        title=topic[:1].upper() + topic[1:],
        hook=hook.text,
        hooks=hooks,
        hook_score=hook.score,
        thesis=brief.angle,
        cta=cta,
        scenes=scenes,
        word_count=word_count,
        estimated_seconds=round(word_count / 2.55, 1),
        generated_by="local",
    )


# ----------------------------------------------------------------------------- llm

SYSTEM = """You are a senior short-form video writer and creative director.
You write 20-45 second vertical videos for a channel. You are concrete, skeptical and
specific. You never invent statistics, dates, or quotes. You never use corporate filler.

Return ONLY JSON with this exact shape:
{
  "title": str,
  "hook": str,
  "hooks": [{"text": str, "score": number, "rationale": str}],
  "thesis": str,
  "cta": str,
  "scenes": [
    {"id": "scene_01", "beat": str, "narration": str, "caption": str,
     "visual": str, "visual_type": "still"|"ai_video", "motion_prompt": str}
  ]
}
Rules:
- 6 to 8 scenes. Total narration must fit the target duration.
- Hard limit: no scene narration longer than 17 words. Split long beats across scenes.
- Scene 1 is the hook; the first sentence must work in the first 1.5 seconds.
- captions are 2-4 words, UPPERCASE, no punctuation.
- visuals describe one concrete shot: subject, lighting, lens, mood. No text, no logos, no UI.
- mark at most 2 scenes as "ai_video"; the rest are "still".
- no em-dash overload, no "imagine", no rhetorical questions stacked.
- the final scene must loop naturally back to the first line.
"""


def _normalise_score(raw: Any, text: str, topic: str) -> float:
    """Models sometimes score out of 10; the UI is a 1-5 scale."""
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = score_hook(text, topic)
    if value > 5.0:
        value = value / 2.0
    return round(max(1.0, min(5.0, value)), 2)


def _llm_script(brief: Brief, channel: dict[str, Any], template: dict[str, Any],
                options: dict[str, Any]) -> Script:
    target = float(options.get("target_seconds") or template.get("target_seconds") or 30)
    claims = [c.model_dump() for c in brief.usable_claims][:8]
    prompt = {
        "topic": brief.topic,
        "angle": brief.angle,
        "summary": brief.summary,
        "audience": channel.get("audience"),
        "positioning": channel.get("positioning"),
        "tone": channel.get("tone"),
        "point_of_view": channel.get("point_of_view"),
        "target_seconds": target,
        "beats": template.get("beats"),
        "banned_phrases": BANNED + (channel.get("domain", {}).get("vocabulary", {}).get("avoid") or []),
        "verified_claims": claims,
        "unverified": not brief.verified,
        "feedback": options.get("feedback") or "",
        "visual_style": channel.get("brand", {}).get("visual_style", ""),
        "motifs": channel.get("brand", {}).get("visual_motifs", []),
        "hero_safe": bool(options.get("hero_safe")),
        "visual_rule": (
            "Every visual must belong to this channel's world and use the supplied "
            "motifs. Never import a space from another industry."
        ),
    }
    if options.get("hero_safe"):
        hero_visuals = (
            channel.get("brand", {}).get("hero_motifs")
            or channel.get("brand", {}).get("video_motifs")
            or []
        )
        prompt["hero_visual"] = hero_visuals[0] if hero_visuals else ""
        prompt["hero_instruction"] = (
            "The first scene becomes an image-to-video hero clip. Use hero_visual as "
            "the basis for scene 1: a wide architectural or landscape establishing "
            "shot. No people, hands, faces, crowds, portraits, or close-ups of body "
            "parts. Prefer an empty, geometric frame that a slow camera move can hold."
        )
    data = llm.json_chat(SYSTEM, json.dumps(prompt, indent=2), temperature=0.8)
    scenes = []
    for i, scene in enumerate(data.get("scenes", [])):
        narration = str(scene.get("narration", "")).strip()
        if not narration:
            continue
        scenes.append(
            ScriptScene(
                id=f"scene_{len(scenes) + 1:02d}",
                narration=narration,
                caption=(str(scene.get("caption", "")).strip().upper()[:40]
                         or caption_from(narration)),
                visual=str(scene.get("visual", "")).strip(),
                visual_type="ai_video" if scene.get("visual_type") == "ai_video" else "still",
                motion_prompt=str(scene.get("motion_prompt", "slow cinematic push in")),
                beat=str(scene.get("beat", "")),
            )
        )
    if len(scenes) < 4:
        raise ValueError("LLM returned too few scenes")

    hooks = [
        Hook(
            text=str(h.get("text", "")).strip(),
            score=_normalise_score(h.get("score"), str(h.get("text", "")), brief.topic),
            rationale=str(h.get("rationale", "")),
        )
        for h in data.get("hooks", []) if str(h.get("text", "")).strip()
    ]
    hook = str(data.get("hook") or (hooks[0].text if hooks else scenes[0].narration))
    if not hooks:
        hooks = [Hook(text=hook, score=score_hook(hook, brief.topic))]
    # Models often list a sharper alternative but leave a weaker line in "hook".
    # Promote the best scored variant instead of shipping the model's first draft.
    best_hook = max(hooks, key=lambda h: h.score)
    if best_hook.score >= 4.0 and best_hook.score > score_hook(hook, brief.topic) + 0.15:
        hook = best_hook.text

    budget = int(target * 2.6)
    total_words = sum(len(s.narration.split()) for s in scenes)
    if total_words > budget * 1.2 and len(scenes) > 5:
        # Keep the hook and the payoff, drop surplus middle beats.
        keep = scenes[:4] + [scenes[-1]]
        for i, scene in enumerate(keep):
            scene.id = f"scene_{i + 1:02d}"
        scenes = keep

    word_count = sum(len(s.narration.split()) for s in scenes)
    return Script(
        title=str(data.get("title") or brief.topic),
        hook=hook,
        hooks=sorted(hooks, key=lambda h: -h.score),
        hook_score=round(
            max(score_hook(hook, brief.topic), best_hook.score if hook == best_hook.text else 0.0),
            2,
        ),
        thesis=str(data.get("thesis") or brief.angle),
        cta=str(data.get("cta") or ""),
        scenes=scenes,
        word_count=word_count,
        estimated_seconds=round(word_count / 2.55, 1),
        generated_by="llm",
    )


CRITIC_SYSTEM = """You are a ruthless short-form video editor. You do not reward effort.
Score the script against what makes someone stop scrolling, then decide whether to keep it.

Return ONLY JSON:
{
  "hook": {"curiosity": 1-5, "specificity": 1-5, "stakes": 1-5, "rhythm": 1-5,
           "overall": 1-5, "verdict": "keep" | "rewrite",
           "improved": "a better hook, or empty string"},
  "issues": ["short, concrete issue"],
  "scene_notes": ["optional note per scene, same order"],
  "fabrication_risk": "none" | "low" | "high"
}
Rules:
- A hook under 4 overall must include a concrete rewrite.
- Penalise generic framing, stacked rhetorical questions, and any number that is not
  in the supplied verified claims.
- Do not add new facts. Do not change the argument, only sharpen it.
"""


def critique_script(script: Script, brief: Brief, channel: dict[str, Any],
                    options: dict[str, Any]) -> tuple[Script, dict[str, Any]]:
    if not llm.available() or not options.get("critic", True):
        return script, {}
    payload = {
        "topic": brief.topic,
        "audience": channel.get("audience"),
        "positioning": channel.get("positioning"),
        "tone": channel.get("tone"),
        "hook": script.hook,
        "hooks": [h.model_dump() for h in script.hooks],
        "scenes": [s.model_dump() for s in script.scenes],
        "verified_claims": [c.model_dump() for c in brief.usable_claims],
        "unverified": not brief.verified,
        "banned_phrases": BANNED,
    }
    try:
        data = llm.json_chat(CRITIC_SYSTEM, json.dumps(payload, indent=2), temperature=0.25,
                             max_tokens=1200)
    except Exception:  # noqa: BLE001
        return script, {}

    hook_data = data.get("hook") or {}
    overall = float(hook_data.get("overall") or 0)
    improved = str(hook_data.get("improved") or "").strip()
    if improved and (hook_data.get("verdict") == "rewrite" or overall < 4):
        fresh = Hook(text=improved, score=max(overall, score_hook(improved, brief.topic)),
                     rationale="critic rewrite")
        script.hooks = sorted([fresh] + script.hooks, key=lambda h: -h.score)[:6]
        script.hook = improved
        script.critique = {
            "scores": hook_data,
            "issues": data.get("issues", []),
            "scene_notes": data.get("scene_notes", []),
            "fabrication_risk": data.get("fabrication_risk", "unknown"),
            "rewritten": True,
        }
    else:
        script.critique = {
            "scores": hook_data,
            "issues": data.get("issues", []),
            "scene_notes": data.get("scene_notes", []),
            "fabrication_risk": data.get("fabrication_risk", "unknown"),
            "rewritten": False,
        }
    if overall:
        script.hook_score = round(max(script.hook_score, overall), 2)
    return script, script.critique


def write_script(brief: Brief, channel: dict[str, Any], template: dict[str, Any],
                 options: dict[str, Any]) -> Script:
    if llm.available() and options.get("use_llm", True):
        try:
            script = _llm_script(brief, channel, template, options)
            if script.word_count >= 40:
                script, _ = critique_script(script, brief, channel, options)
                return script
        except Exception:  # noqa: BLE001 - fall back rather than fail a job
            pass
    return _local_script(brief, channel, template, options)
