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
from .schemas import (
    Brief,
    ContentPlan,
    ContentScore,
    Hook,
    HookVariant,
    RetentionBeat,
    ScoreDimension,
    Script,
    ScriptScene,
    ShotPlan,
)

BANNED = [
    "in today's fast-paced world", "game-changer", "game changer", "delve",
    "unlock the power", "harness the power", "revolutionize", "seamless",
    "unprecedented", "cutting-edge", "in the ever-evolving", "it's important to note",
    "at the end of the day", "the fact of the matter",
]


def words_per_second(channel: dict[str, Any] | None = None,
                     options: dict[str, Any] | None = None) -> float:
    """Narration rate calibrated to the local voice, not a generic estimate."""
    if options and options.get("words_per_second"):
        return max(1.2, float(options["words_per_second"]))
    value = ((channel or {}).get("voice") or {}).get("words_per_second")
    return max(1.2, float(value or 2.05))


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


FORMAT_HOOKS: dict[str, list[str]] = {
    "contrarian": [
        "The standard story about {t} is missing the constraint that decides it.",
        "Everyone is watching {t}. The leverage is somewhere else.",
    ],
    "mechanism": [
        "Here is the mechanism behind {t}, in one pass.",
        "{t} looks complicated until you separate what scales from what does not.",
    ],
    "what_if": [
        "What if {t} stopped working tomorrow?",
        "What if the constraint behind {t} disappeared overnight?",
        "What if everyone is solving {t} at the wrong layer?",
    ],
    "myth_reality": [
        "The story about {t} is not wrong. It is incomplete.",
        "{t} is not the thing you think it is.",
    ],
    "three_mistakes": [
        "You are optimizing {t} in the wrong place.",
        "Three quiet mistakes are making {t} harder than it needs to be.",
    ],
    "before_after": [
        "{t} did not change. The constraint did.",
        "The old playbook for {t} is now the expensive one.",
    ],
    "pov_walkthrough": [
        "You are the one who has to make {t} work.",
        "You have one decision to make about {t}. Most people get it backwards.",
    ],
    "case_study": [
        "{t} looked like a straight line. Then it bent.",
        "The most useful part of {t} is the turn nobody repeats.",
    ],
    "loop_essay": [
        "{t}, in one loop.",
        "One idea about {t} that keeps paying off.",
    ],
}


def hook_candidates(topic: str, template: dict[str, Any], limit: int = 10) -> list[Hook]:
    raw = short_topic(topic)
    # "Why X" and "How X" read badly inside a "What if..." hook. Strip the
    # question stem for the spoken line; the script can still use the full topic.
    t = re.sub(r"^(why|how|what|when|where)\s+", "", raw, flags=re.I).strip() or raw
    format_id = str(template.get("id") or "contrarian")
    base = [
        f"Almost every take on {t} stops one question too early.",
        f"The story you've heard about {t} is missing the layer that matters.",
        f"{t[:1].upper() + t[1:]} looks obvious. That's the problem.",
        f"If {t} feels confusing, you're looking at the wrong layer.",
        f"Here's the version of {t} that doesn't get posted.",
    ]
    base.extend(text.format(t=t) for text in FORMAT_HOOKS.get(format_id, []))
    style = (template.get("hook_style") or "").lower()
    if "question" in style:
        base.insert(0, f"What if everything you believe about {t} is backwards?")
    if "number" in style:
        base.insert(0, f"One detail about {t} explains more than the entire headline.")
    unique = list(dict.fromkeys(h for h in base if h.strip()))
    format_specific = set(text.format(t=t) for text in FORMAT_HOOKS.get(format_id, []))
    hooks = [
        Hook(
            text=h,
            score=round(min(5.0, score_hook(h, topic) + (0.8 if h in format_specific else 0.0)), 2),
        )
        for h in unique
    ]
    hooks.sort(key=lambda h: (-h.score, h.text))
    return hooks[:limit]


FORMAT_CONTENT: dict[str, dict[str, str]] = {
    "contrarian": {
        "share_trigger": "surprise",
        "save_trigger": "framework",
        "comment_prompt": "Which constraint do you see first?",
    },
    "mechanism": {
        "share_trigger": "utility",
        "save_trigger": "framework",
        "comment_prompt": "Where does this mechanism break first?",
    },
    "what_if": {
        "share_trigger": "surprise",
        "save_trigger": "framework",
        "comment_prompt": "What would you do first?",
    },
    "myth_reality": {
        "share_trigger": "identity",
        "save_trigger": "framework",
        "comment_prompt": "Which part did you believe too?",
    },
    "three_mistakes": {
        "share_trigger": "utility",
        "save_trigger": "checklist",
        "comment_prompt": "Which one are you fixing first?",
    },
    "before_after": {
        "share_trigger": "utility",
        "save_trigger": "checklist",
        "comment_prompt": "What changed for you?",
    },
    "pov_walkthrough": {
        "share_trigger": "identity",
        "save_trigger": "framework",
        "comment_prompt": "What would you decide here?",
    },
    "case_study": {
        "share_trigger": "surprise",
        "save_trigger": "framework",
        "comment_prompt": "What would you have done differently?",
    },
    "loop_essay": {
        "share_trigger": "emotion",
        "save_trigger": "framework",
        "comment_prompt": "What did this make you notice?",
    },
}


PLANNER_SYSTEM = """You are a short-form content strategist. Build the plan before the script.
Return ONLY JSON with this shape:
{
  "format": str,
  "promise": str,
  "tension": str,
  "open_loop": str,
  "payoff": str,
  "loop_line": str,
  "share_trigger": "identity"|"utility"|"surprise"|"controversy"|"emotion",
  "save_trigger": str,
  "comment_prompt": str,
  "tone": str,
  "hooks": [{"text": str, "spoken": str, "type": str, "on_screen": str,
             "first_frame": str, "scores": {"clarity": 1-5, "curiosity": 1-5,
             "specificity": 1-5, "stakes": 1-5, "rhythm": 1-5}, "rationale": str}],
  "retention": [{"at": number, "purpose": str, "viewer_question": str,
                 "new_information": str, "visual_change": str, "audio_change": str}],
  "shots": [{"scene_id": str, "shot_size": str, "camera_move": str,
             "subject": str, "purpose": str, "lighting": str,
             "pattern_interrupt": str}],
  "claim_notes": [str]
}
Rules:
- One promise, one open loop, one payoff. The promise must be understandable in 3 seconds.
- The viewer must get new information or a visual change every 2.5 to 4 seconds.
- 8 to 10 hook variants. They must be different angles, not rewordings.
- Hooks must be concrete and speakable in under 4 seconds. Avoid generic AI/future hype.
- The loop line must recontextualize the first line and make the ending feel intentional.
- Use only verified claims. If the brief is unverified, stay qualitative and put the
  constraint in claim_notes.
- Shots must have one job each. Alternate wide/medium/close and static/moving.
- No fabricated numbers, dates, quotes or named claims.
"""


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _hook_from_data(item: dict[str, Any], topic: str) -> HookVariant:
    text = str(item.get("text") or "").strip()
    scores_raw = item.get("scores") if isinstance(item.get("scores"), dict) else {}
    scores = {
        str(key): round(max(1.0, min(5.0, _as_float(value, 3.0))), 2)
        for key, value in scores_raw.items()
    }
    score = _as_float(item.get("score"), 0.0)
    if score <= 0 and scores:
        score = round(sum(scores.values()) / len(scores), 2)
    if score <= 0:
        score = score_hook(text, topic)
    return HookVariant(
        text=text,
        spoken=str(item.get("spoken") or text).strip(),
        type=str(item.get("type") or "statement").strip(),
        on_screen=str(item.get("on_screen") or caption_from(text)).strip().upper(),
        first_frame=str(item.get("first_frame") or "").strip(),
        scores=scores,
        score=round(max(1.0, min(5.0, score)), 2),
        rationale=str(item.get("rationale") or "").strip(),
    )


def _public_claim_notes(brief: Brief) -> list[str]:
    notes = [
        str(note).strip() for note in brief.notes
        if note and not re.search(r"\b(failed|failure|traceback|http \d|error)\b", str(note), re.I)
    ]
    if notes:
        return notes[:6]
    return [] if brief.verified else ["unverified — claims stay qualitative"]


def _fallback_plan(brief: Brief, channel: dict[str, Any], template: dict[str, Any],
                   options: dict[str, Any]) -> ContentPlan:
    topic = clean_topic(brief.topic)
    format_id = str(options.get("format") or template.get("id") or "contrarian")
    target = float(options.get("target_seconds") or template.get("target_seconds") or 24)
    content = FORMAT_CONTENT.get(format_id, FORMAT_CONTENT["contrarian"])
    hooks = [
        HookVariant(
            text=hook.text,
            spoken=hook.text,
            type="statement" if "?" not in hook.text else "question",
            on_screen=caption_from(hook.text),
            score=hook.score,
            rationale="deterministic hook bank",
        )
        for hook in hook_candidates(topic, template)
    ]
    retention = [
        RetentionBeat(at=0, purpose="hook", viewer_question="Is this about me?",
                      new_information="the promise", visual_change="hard cut in"),
        RetentionBeat(at=2, purpose="context", viewer_question="What is the tension?",
                      new_information="the obvious story", visual_change="new angle"),
        RetentionBeat(at=5, purpose="escalation", viewer_question="What am I missing?",
                      new_information="the first mechanism", visual_change="insert or punch-in"),
        RetentionBeat(at=max(8, target * 0.45), purpose="turn", viewer_question="Is that really it?",
                      new_information="the constraint", visual_change="contrast shot"),
        RetentionBeat(at=max(12, target * 0.72), purpose="payoff", viewer_question="What should I do with this?",
                      new_information="the takeaway", visual_change="clean held frame"),
        RetentionBeat(at=max(15, target - 2), purpose="loop", viewer_question="Wait, say that again?",
                      new_information="the recontextualized first line", visual_change="loop frame"),
    ]
    shot_sizes = ["wide", "medium", "close", "medium", "wide", "close"]
    moves = ["push_in", "static", "punch_in", "parallax", "pull_out", "static"]
    interrupts = ["none", "punch_in", "cut", "punch_in", "punch_in", "none"]
    shots = [
        ShotPlan(
            scene_id=f"scene_{i + 1:02d}",
            shot_size=shot_sizes[i % len(shot_sizes)],
            camera_move=moves[i % len(moves)],
            subject=template.get("name", format_id),
            purpose=retention[min(i, len(retention) - 1)].purpose,
            lighting="motivated practical light",
            pattern_interrupt=interrupts[i % len(interrupts)],
        )
        for i in range(6)
    ]
    return ContentPlan(
        format=format_id,
        audience=str(channel.get("audience") or ""),
        promise=f"You will understand what actually decides {topic}.",
        tension=f"The obvious story about {topic} misses the constraint underneath.",
        open_loop=f"What actually decides {topic}?",
        payoff="The constraint, not the headline.",
        loop_line=f"The constraint was the story behind {topic}.",
        share_trigger=content["share_trigger"],
        save_trigger=content["save_trigger"],
        comment_prompt=content["comment_prompt"],
        tone=", ".join(channel.get("tone") or []),
        hooks=hooks,
        retention=retention,
        shots=shots,
        claim_notes=_public_claim_notes(brief),
        generated_by="local",
    )


def plan_content(brief: Brief, channel: dict[str, Any], template: dict[str, Any],
                 options: dict[str, Any]) -> ContentPlan:
    """Build the creative plan that the script must execute."""
    fallback = _fallback_plan(brief, channel, template, options)
    if not llm.available() or not options.get("use_llm", True):
        return fallback
    target = float(options.get("target_seconds") or template.get("target_seconds") or 24)
    prompt = {
        "topic": brief.topic,
        "angle": brief.angle,
        "summary": brief.summary,
        "audience": channel.get("audience"),
        "positioning": channel.get("positioning"),
        "tone": channel.get("tone"),
        "format": fallback.format,
        "format_beats": template.get("beats"),
        "target_seconds": target,
        "verified_claims": [c.model_dump() for c in brief.usable_claims][:8],
        "unverified": not brief.verified,
        "banned_phrases": BANNED + (channel.get("domain", {}).get("vocabulary", {}).get("avoid") or []),
        "feedback": options.get("feedback") or "",
        "visual_style": channel.get("brand", {}).get("visual_style", ""),
        "motifs": channel.get("brand", {}).get("visual_motifs", []),
        "hook_bank": [h.text for h in fallback.hooks[:6]],
    }
    try:
        data = llm.json_chat(PLANNER_SYSTEM, json.dumps(prompt, indent=2), temperature=0.8,
                             max_tokens=6000)
    except Exception:  # noqa: BLE001
        return fallback

    hooks = [
        _hook_from_data(item, brief.topic)
        for item in (data.get("hooks") or [])
        if isinstance(item, dict) and str(item.get("text") or "").strip()
    ]
    hooks = [h for h in hooks if h.text][:10]
    if len(hooks) < 3:
        hooks = fallback.hooks
    hooks.sort(key=lambda h: (-h.score, h.text))

    def beats(raw: Any) -> list[RetentionBeat]:
        out = []
        for item in raw or []:
            if not isinstance(item, dict):
                continue
            out.append(RetentionBeat(
                at=max(0.0, _as_float(item.get("at"), 0.0)),
                purpose=str(item.get("purpose") or "").strip(),
                viewer_question=str(item.get("viewer_question") or "").strip(),
                new_information=str(item.get("new_information") or "").strip(),
                visual_change=str(item.get("visual_change") or "").strip(),
                audio_change=str(item.get("audio_change") or "").strip(),
            ))
        return sorted(out, key=lambda b: b.at) or fallback.retention

    def shots(raw: Any) -> list[ShotPlan]:
        out = []
        for item in raw or []:
            if not isinstance(item, dict):
                continue
            out.append(ShotPlan(
                scene_id=str(item.get("scene_id") or f"scene_{len(out) + 1:02d}"),
                shot_size=str(item.get("shot_size") or "medium"),
                camera_move=str(item.get("camera_move") or "static"),
                subject=str(item.get("subject") or ""),
                purpose=str(item.get("purpose") or ""),
                lighting=str(item.get("lighting") or ""),
                pattern_interrupt=str(item.get("pattern_interrupt") or "none"),
            ))
        return out or fallback.shots

    allowed = set((channel.get("defaults", {}).get("template_pool") or [])) or set(
        (channel.get("templates") or {}).keys()
    )
    chosen_format = str(data.get("format") or fallback.format)
    if allowed and chosen_format not in allowed:
        chosen_format = fallback.format

    return ContentPlan(
        format=chosen_format,
        audience=str(data.get("audience") or fallback.audience),
        promise=str(data.get("promise") or fallback.promise).strip(),
        tension=str(data.get("tension") or fallback.tension).strip(),
        open_loop=str(data.get("open_loop") or fallback.open_loop).strip(),
        payoff=str(data.get("payoff") or fallback.payoff).strip(),
        loop_line=str(data.get("loop_line") or fallback.loop_line).strip(),
        share_trigger=str(data.get("share_trigger") or fallback.share_trigger).strip(),
        save_trigger=str(data.get("save_trigger") or fallback.save_trigger).strip(),
        comment_prompt=str(data.get("comment_prompt") or fallback.comment_prompt).strip(),
        tone=str(data.get("tone") or fallback.tone).strip(),
        hooks=hooks,
        retention=beats(data.get("retention")),
        shots=shots(data.get("shots")),
        claim_notes=[str(x) for x in (data.get("claim_notes") or fallback.claim_notes)][:8],
        generated_by="llm",
    )


CONTENT_SCORE_SYSTEM = """You are a short-form retention editor. Score the plan and script.
Return ONLY JSON:
{
  "scores": {"hook": 0-10, "promise_payoff": 0-10, "retention": 0-10,
              "triggers": 0-10, "visual": 0-10, "loop": 0-10},
  "issues": [str],
  "fixes": [str]
}
Rules:
- Judge what a cold viewer on a feed would experience, not literary quality.
- Hook: would the first sentence stop a scroll? Is it concrete and speakable?
- Promise/payoff: is there one clear promise, and does the payoff land before the end?
- Retention: is there new information or a visual change every 2.5-4 seconds?
- Triggers: is there a real reason to share, save or comment, not a generic CTA?
- Visual: one job per shot, variety, no repeated composition.
- Loop: does the last line make the first line feel different?
- Penalise generic AI/future hype, stacked rhetorical questions, and clickbait that
the script does not pay off.
- A clear, concrete hook can score 8-10; do not punish brevity.
- Trigger score includes the plan's share/save/comment design, not only a spoken CTA.
- Do not add facts. Do not change the argument.
"""


def _tokens(text: str) -> set[str]:
    stop = {"the", "a", "an", "is", "are", "was", "were", "of", "to", "and", "it",
            "that", "this", "you", "we", "they", "in", "on", "for", "with", "as", "be"}
    return {w.lower() for w in re.findall(r"[A-Za-z0-9'’.-]+", text or "") if w.lower() not in stop}


def _deterministic_score(script: Script, plan: ContentPlan, brief: Brief,
                         options: dict[str, Any]) -> tuple[list[ScoreDimension], list[str], list[str]]:
    issues: list[str] = []
    fixes: list[str] = []
    narration = " ".join(s.narration for s in script.scenes)
    target = float(options.get("target_seconds") or 24)
    hook_words = len(script.hook.split())
    hook = max(0.0, min(10.0, script.hook_score * 2))
    if hook_words > 14:
        hook = max(0.0, hook - 1.5)
        issues.append("hook is longer than 14 words")
        fixes.append("Cut the hook to one speakable sentence.")
    if any(phrase in script.hook.lower() for phrase in BANNED):
        hook = max(0.0, hook - 2)
        issues.append("hook uses a banned generic phrase")

    promise = 5.0
    if plan.promise:
        promise += 2
    if plan.payoff:
        promise += 2
    if plan.open_loop:
        promise += 1
    if not plan.promise or not plan.payoff:
        issues.append("promise or payoff is missing")
        fixes.append("State the promise in one sentence and the payoff before the last beat.")

    retention = 4.0
    if 4 <= len(script.scenes) <= 7:
        retention += 2
    else:
        issues.append("scene count is outside the 4-7 sweet spot")
    if script.estimated_seconds <= target * 1.12:
        retention += 2
    else:
        issues.append("script runs longer than the target")
        fixes.append("Trim one middle beat or shorten each scene.")
    if max((len(s.narration.split()) for s in script.scenes), default=0) <= 17:
        retention += 2
    else:
        issues.append("a scene has more than 17 words")
        fixes.append("Split the longest scene into two visual beats.")

    triggers = 5.0 + sum(bool(x) for x in (plan.share_trigger, plan.save_trigger, plan.comment_prompt))
    if not plan.share_trigger:
        issues.append("no share trigger")
        fixes.append("Add one identity, utility, surprise or controversy reason to share.")

    visual = 4.0
    sizes = {s.shot_size for s in plan.shots}
    if len(plan.shots) >= 5:
        visual += 2
    if len(sizes) >= 2:
        visual += 2
    if any(s.pattern_interrupt and s.pattern_interrupt != "none" for s in plan.shots[1:]):
        visual += 2
    else:
        issues.append("no pattern interrupts in the shot plan")
        fixes.append("Add a cut, punch-in or insert every 2.5 to 4 seconds.")

    first = _tokens(script.scenes[0].narration if script.scenes else "")
    last = _tokens(plan.loop_line or (script.scenes[-1].narration if script.scenes else ""))
    overlap = len(first & last)
    loop = 4.0 + min(4.0, overlap * 1.5)
    if plan.loop_line:
        loop += 1
    else:
        issues.append("no loop line")
        fixes.append("Write a last line that recontextualizes the first line.")

    claims = 10.0 if brief.verified else 8.0
    if not brief.verified and re.search(r"\b\d+(?:[.,]\d+)?\b", narration):
        claims = 3.0
        issues.append("unverified script contains a specific number")
        fixes.append("Remove the number or attach a verified source.")
    if not brief.verified:
        issues.append("research is unverified; keep claims qualitative")

    dims = [
        ScoreDimension(id="hook", label="Hook", score=round(min(10, hook), 1)),
        ScoreDimension(id="promise_payoff", label="Promise + payoff", score=round(min(10, promise), 1)),
        ScoreDimension(id="retention", label="Retention shape", score=round(min(10, retention), 1)),
        ScoreDimension(id="triggers", label="Share / save / comment", score=round(min(10, triggers), 1)),
        ScoreDimension(id="visual", label="Visual variety", score=round(min(10, visual), 1)),
        ScoreDimension(id="loop", label="Loop", score=round(min(10, loop), 1)),
        ScoreDimension(id="claims", label="Claim safety", score=round(min(10, claims), 1)),
    ]
    return dims, list(dict.fromkeys(issues))[:8], list(dict.fromkeys(fixes))[:6]


def score_content(script: Script, plan: ContentPlan, brief: Brief, channel: dict[str, Any],
                  options: dict[str, Any]) -> ContentScore:
    dims, issues, fixes = _deterministic_score(script, plan, brief, options)
    generated_by = "local"
    if llm.available() and script.generated_by == "llm" and options.get("content_critic", True):
        try:
            data = llm.json_chat(
                CONTENT_SCORE_SYSTEM,
                json.dumps({
                    "topic": brief.topic,
                    "format": plan.format,
                    "promise": plan.promise,
                    "payoff": plan.payoff,
                    "loop_line": plan.loop_line,
                    "hook": script.hook,
                    "scenes": [s.model_dump() for s in script.scenes],
                    "retention": [b.model_dump() for b in plan.retention],
                    "verified": brief.verified,
                    "verified_claims": [c.model_dump() for c in brief.usable_claims][:8],
                }, indent=2),
                temperature=0.2,
                max_tokens=1200,
            )
            raw_scores = data.get("scores") if isinstance(data.get("scores"), dict) else {}
            by_id = {d.id: d for d in dims}
            # The judge is useful for taste; deterministic checks are better at
            # structure. Blend them so a strong script is not failed for one
            # subjective dimension (especially triggers, which live in the plan).
            judge_weight = {
                "hook": 0.6, "promise_payoff": 0.6, "retention": 0.5,
                "triggers": 0.25, "visual": 0.5, "loop": 0.5,
            }
            for key, value in raw_scores.items():
                if key not in by_id or key == "claims":
                    continue
                judge = max(0.0, min(10.0, _as_float(value, by_id[key].score)))
                weight = judge_weight.get(key, 0.5)
                by_id[key].score = round(judge * weight + by_id[key].score * (1 - weight), 1)
            issues.extend(str(x) for x in (data.get("issues") or []))
            fixes.extend(str(x) for x in (data.get("fixes") or []))
            generated_by = "llm+local"
        except Exception:  # noqa: BLE001
            pass
    weights = {
        "hook": 0.25, "promise_payoff": 0.20, "retention": 0.20,
        "triggers": 0.15, "visual": 0.10, "loop": 0.05, "claims": 0.05,
    }
    total = round(sum(d.score * weights.get(d.id, 0.0) for d in dims) * 10)
    hook_dim = next((d for d in dims if d.id == "hook"), None)
    passed = total >= 70 and (hook_dim is None or hook_dim.score >= 5.5)
    return ContentScore(
        total=total,
        dimensions=dims,
        issues=list(dict.fromkeys(issues))[:10],
        fixes=list(dict.fromkeys(fixes))[:8],
        passed=passed,
        generated_by=generated_by,
    )

# --------------------------------------------------------------------------- local

def _local_script(brief: Brief, channel: dict[str, Any], template: dict[str, Any],
                  options: dict[str, Any], plan: ContentPlan | None = None) -> Script:
    topic = clean_topic(brief.topic)
    t = short_topic(topic)
    tmpl_id = (plan.format if plan else None) or template.get("id", "contrarian")
    target = float(options.get("target_seconds") or template.get("target_seconds") or 24)
    wps = words_per_second(channel, options)

    if plan and plan.hooks:
        hooks = [Hook(text=h.text, score=h.score, rationale=h.rationale) for h in plan.hooks]
    else:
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
    elif tmpl_id == "what_if":
        lines = [
            ("hook", f"What if {t} stopped working tomorrow?", "WHAT IF IT STOPPED"),
            ("context", "The first effect is obvious. The second one is the story.",
             "THE SECOND EFFECT"),
            ("step", "Remove the constraint and the incentives rearrange themselves.",
             "THE INCENTIVES MOVE"),
            ("step", "The people closest to the old constraint get hurt first.",
             "WHO FEELS IT FIRST"),
            ("twist", "The winners are not the fastest. They are the ones already positioned for the new bottleneck.",
             "POSITIONED FOR THE BOTTLENECK"),
            ("payoff", "So ask what becomes scarce after the change, not what becomes cheap.",
             "WHAT BECOMES SCARCE"),
        ]
    elif tmpl_id == "myth_reality":
        lines = [
            ("hook", f"The story about {t} is not wrong. It is incomplete.", "INCOMPLETE, NOT WRONG"),
            ("context", "The simple version is easy to repeat, which is why it spread.",
             "EASY TO REPEAT"),
            ("step", "But it leaves out the constraint that made the simple version possible.",
             "THE MISSING CONSTRAINT"),
            ("step", "Once the constraint moves, the old explanation stops predicting anything.",
             "WHEN THE CONSTRAINT MOVES"),
            ("twist", "The useful question is not whether the story is true. It is when it stops being true.",
             "WHEN DOES IT STOP"),
            ("payoff", "Keep the mechanism. Throw away the certainty.",
             "KEEP THE MECHANISM"),
        ]
    elif tmpl_id == "three_mistakes":
        lines = [
            ("hook", f"You are optimizing {t} in the wrong place.", "WRONG PLACE"),
            ("context", "The first mistake is treating the visible number as the lever.",
             "MISTAKE ONE"),
            ("step", "The second is copying a playbook without the constraint that made it work.",
             "MISTAKE TWO"),
            ("step", "The third is fixing the symptom faster than the system can absorb it.",
             "MISTAKE THREE"),
            ("twist", "All three feel productive because they produce motion, not progress.",
             "MOTION IS NOT PROGRESS"),
            ("payoff", "Find the constraint. Change one thing. Measure the second-order effect.",
             "ONE THING, THEN MEASURE"),
        ]
    elif tmpl_id == "before_after":
        lines = [
            ("hook", f"{t[:1].upper() + t[1:]} did not change. The constraint did.", "THE CONSTRAINT MOVED"),
            ("context", "The old playbook was rational under the old constraint.",
             "RATIONAL THEN"),
            ("step", "Then the bottleneck moved, and the same playbook became expensive.",
             "EXPENSIVE NOW"),
            ("step", "The people who noticed first did not work harder. They re-read the constraint.",
             "RE-READ THE CONSTRAINT"),
            ("twist", "Most teams keep optimizing the old bottleneck for another quarter.",
             "THE OLD BOTTLENECK"),
            ("payoff", "Change the constraint you are optimizing against, not just the effort.",
             "CHANGE THE TARGET"),
        ]
    elif tmpl_id == "pov_walkthrough":
        lines = [
            ("hook", f"You are the one who has to make {t} work.", "YOU ARE THE OPERATOR"),
            ("context", "You have the dashboard, the deadline, and no clean explanation.",
             "THE DASHBOARD"),
            ("step", "The obvious move is to add capacity. That is usually the expensive move.",
             "THE EXPENSIVE MOVE"),
            ("step", "The cheaper move is to find which decision is creating the queue.",
             "FIND THE QUEUE"),
            ("twist", "The queue is rarely where the work happens. It is where the handoff happens.",
             "THE HANDOFF"),
            ("payoff", "Fix the handoff. The capacity problem often disappears.",
             "FIX THE HANDOFF"),
        ]
    elif tmpl_id == "case_study":
        lines = [
            ("hook", f"{t[:1].upper() + t[1:]} looked like a straight line. Then it bent.", "THEN IT BENT"),
            ("context", "At the start, the obvious move looked like the safe one.",
             "THE SAFE MOVE"),
            ("turn", "Then a constraint tightened, and the safe move became expensive.",
             "THE TURN"),
            ("cost", "The people who adapted were not smarter. They were closer to the constraint.",
             "CLOSER TO THE CONSTRAINT"),
            ("insight", "Advantage rarely announces itself. It accumulates in small, unglamorous choices.",
             "ADVANTAGE ACCUMULATES"),
            ("payoff", "When the story gets told, look for the turn, not the headline.",
             "LOOK FOR THE TURN"),
        ]
    elif tmpl_id == "loop_essay":
        lines = [
            ("hook", f"One idea about {t} that keeps paying off.", "ONE IDEA"),
            ("context", "It is not the loudest variable. It is the one everything else depends on.",
             "THE DEPENDENCY"),
            ("step", "Change it and the whole system looks different.",
             "CHANGE ONE THING"),
            ("payoff", "The constraint was the story.", "THE CONSTRAINT"),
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

    # The hook is both the spoken first line and the on-screen promise. Keeping
    # them identical prevents the title/caption from arguing with the narration.
    if lines:
        lines[0] = (lines[0][0], hook.text, lines[0][2])

    # Beat budget: trim to the requested duration at the calibrated voice rate.
    budget = max(38, int(target * wps))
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
    cta = (plan.comment_prompt if plan and plan.comment_prompt else
           channel.get("defaults", {}).get("cta") or "Follow for the parts the headlines skip.")
    if used + len(cta.split()) <= budget + 10:
        scenes.append(
            ScriptScene(
                id=f"scene_{len(scenes) + 1:02d}",
                narration=(plan.loop_line if plan and plan.loop_line else cta),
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
        estimated_seconds=round(word_count / wps, 1),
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
- 5 to 7 scenes. Total narration must fit the target duration.
- Word budget: target_seconds x 2.55 words. Do not exceed it.
- Hard limit: no scene narration longer than 17 words. Split long beats across scenes.
- Scene 1 is the hook; the first spoken sentence must work in the first 1.5 seconds.
- Follow the content_plan exactly: promise, open_loop, payoff, loop_line and retention.
- The final two scenes are mandatory: a distinct PAYOFF scene, then the LOOP scene.
- Never drop the payoff to fit the duration. Shorten the middle scenes instead.
- The final line must be the loop_line (or a natural variation of it), not a generic CTA.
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
                options: dict[str, Any], plan: ContentPlan | None = None) -> Script:
    target = float(options.get("target_seconds") or template.get("target_seconds") or 24)
    wps = words_per_second(channel, options)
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
        "word_budget": int(target * wps),
        "format": (plan.format if plan else template.get("id")),
        "beats": template.get("beats"),
        "content_plan": plan.model_dump() if plan else {},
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

    # The hook is the spoken first line. If the model wrote a stronger hook than
    # the first scene, use it there instead of letting the title and voice diverge.
    if hook and scenes:
        scenes[0].narration = hook

    budget = int(target * wps)
    total_words = sum(len(s.narration.split()) for s in scenes)
    if total_words > budget * 1.12 and len(scenes) > 4:
        # Keep the hook, one mechanism beat, the payoff and the loop. A 22-second
        # reel cannot hold seven distinct beats without rushing the voice.
        payoff_index = next(
            (i for i, scene in enumerate(scenes[:-1])
             if scene.beat.lower() in ("payoff", "fix", "answer", "turn")),
            None,
        )
        middle = scenes[1:2] if len(scenes) > 3 else []
        keep = scenes[:1] + middle + ([scenes[payoff_index]] if payoff_index is not None else []) + [scenes[-1]]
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
        cta=str(data.get("cta") or (plan.comment_prompt if plan else "") or ""),
        scenes=scenes,
        word_count=word_count,
        estimated_seconds=round(word_count / wps, 1),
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
        if script.scenes:
            script.scenes[0].narration = improved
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
                 options: dict[str, Any], plan: ContentPlan | None = None) -> Script:
    if llm.available() and options.get("use_llm", True):
        try:
            script = _llm_script(brief, channel, template, options, plan=plan)
            if script.word_count >= 40:
                script, _ = critique_script(script, brief, channel, options)
                return script
        except Exception:  # noqa: BLE001 - fall back rather than fail a job
            pass
    return _local_script(brief, channel, template, options, plan=plan)
