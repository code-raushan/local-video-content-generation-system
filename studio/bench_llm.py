"""Benchmark candidate text models on the real script-generation task.

Usage: studio bench-llm [--models m1,m2] [--top 3] [--apply]

Scoring is deterministic and opinionated: schema validity, scene budget, caption
discipline, visual specificity, banned-phrase count, and (because research is
optional) penalises invented numbers.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from . import llm
from .config import ROOT, load_channel, save_settings, settings
from .writer import BANNED, SYSTEM

TOPICS = [
    "Why Nvidia dominates AI infrastructure",
    "The real reason subscription businesses fail",
]

DEFAULT_MODELS = [
    "gpt-6-luna",
    "gpt-5.6-luna",
    "claude-haiku-5-5",
    "gemini-4-argon",
    "grok-4.7",
    "kimi-k3.1-pro",
    "qwen3.8-max",
    "glm-5.3",
    "deepseek-v4-pro",
    "minimax-m3",
    "deepseek-v4.1-flash-free",
    "glm-5.3-flash-free",
    "big-pickle",
    "mimo-v2.6-flash-free",
    "pulse-alpha-free",
]


def prompt_for(topic: str, channel: dict[str, Any], template: dict[str, Any]) -> dict[str, Any]:
    return {
        "topic": topic,
        "angle": f"The non-obvious mechanism behind {topic}",
        "summary": "",
        "audience": channel.get("audience"),
        "positioning": channel.get("positioning"),
        "tone": channel.get("tone"),
        "point_of_view": channel.get("point_of_view"),
        "target_seconds": template.get("target_seconds", 28),
        "beats": template.get("beats"),
        "banned_phrases": BANNED,
        "verified_claims": [],
        "unverified": True,
        "feedback": "",
        "visual_style": channel.get("brand", {}).get("visual_style", ""),
        "motifs": channel.get("brand", {}).get("visual_motifs", []),
    }


def score_script(data: Any, topic: str, target_seconds: float = 28.0) -> tuple[int, list[str]]:
    notes: list[str] = []
    if not isinstance(data, dict):
        return 0, ["not a JSON object"]
    scenes = data.get("scenes") or []
    score = 0.0

    score += 20
    if not isinstance(scenes, list) or not scenes:
        return 5, ["no scenes"]

    if 5 <= len(scenes) <= 8:
        score += 15
    elif len(scenes) == 4:
        score += 6
        notes.append("only 4 scenes")
    else:
        notes.append(f"{len(scenes)} scenes")

    words = sum(len(str(s.get("narration", "")).split()) for s in scenes)
    target_words = target_seconds * 2.55
    ratio = words / target_words if target_words else 0
    if 0.7 <= ratio <= 1.3:
        score += 15
    elif 0.55 <= ratio <= 1.5:
        score += 8
        notes.append(f"word budget {ratio:.0%}")
    else:
        notes.append(f"word budget off ({words} words)")

    captions = [str(s.get("caption", "")) for s in scenes]
    good_caps = sum(
        1 for c in captions
        if 1 <= len(c.split()) <= 4 and c == c.upper() and not re.search(r"[.,!?;:]", c)
    )
    score += 10 * good_caps / max(1, len(captions))
    if good_caps < len(captions):
        notes.append(f"{len(captions) - good_caps} bad captions")

    hooks = data.get("hooks") or []
    if len(hooks) >= 3:
        score += 5
    elif hooks:
        score += 2

    visuals = [str(s.get("visual", "")) for s in scenes]
    specific = sum(1 for v in visuals if len(v.split()) >= 6)
    score += 10 * specific / max(1, len(visuals))
    if specific < len(visuals):
        notes.append(f"{len(visuals) - specific} vague visuals")

    hook = str(data.get("hook", ""))
    hook_words = len(hook.split())
    if 6 <= hook_words <= 18:
        score += 5
    else:
        notes.append(f"hook {hook_words} words")

    low = " ".join([hook] + [str(s.get("narration", "")) for s in scenes]).lower()
    banned = [p for p in BANNED if p in low]
    if banned:
        score -= 8 * len(banned)
        notes.append(f"banned: {', '.join(banned[:3])}")

    digits = len(re.findall(r"\b\d[\d,.%]*\b", low))
    if digits:
        score -= min(12, 4 * digits)
        notes.append(f"{digits} unsourced numbers")

    first_words = [str(s.get("narration", "")).split(" ")[0].lower() for s in scenes if s.get("narration")]
    variety = len(set(first_words)) / max(1, len(first_words))
    score += 5 * variety

    final = str(scenes[-1].get("narration", "")).lower() if scenes else ""
    if any(k in final for k in ("follow", "watch", "ask", "remember", "next time", "stop")):
        score += 5
    else:
        notes.append("weak ending")

    placeholders = ("lorem", "{", "}", "todo", "insert ")
    if any(p in low for p in placeholders):
        score -= 10
        notes.append("placeholder text")

    if topic.split()[0].lower() in low or topic.split()[-1].lower() in low:
        score += 5
    else:
        notes.append("topic barely referenced")

    return int(max(0, min(100, round(score)))), notes


def run(models: list[str], topics: list[str], top: int = 3, apply_best: bool = False,
        out_path: Path | None = None) -> dict[str, Any]:
    channel = load_channel("tech-ai")
    template = channel["templates"]["contrarian"]
    results: list[dict[str, Any]] = []

    for model in models:
        print(f"\n→ {model}")
        entry: dict[str, Any] = {"model": model, "runs": [], "score": 0.0, "errors": 0}
        for topic in topics:
            started = time.time()
            try:
                data = llm.json_chat(
                    SYSTEM,
                    json.dumps(prompt_for(topic, channel, template), indent=2),
                    model=model,
                    temperature=0.8,
                    max_tokens=3500,
                )
                elapsed = time.time() - started
                score, notes = score_script(data, topic, template.get("target_seconds", 28))
                entry["runs"].append({
                    "topic": topic, "seconds": round(elapsed, 1), "score": score,
                    "notes": notes, "data": data,
                })
                print(f"   {score:>3}/100 · {elapsed:>5.1f}s · {len(data.get('scenes', []))} scenes"
                      + (f" · {', '.join(notes[:2])}" if notes else ""))
            except Exception as exc:  # noqa: BLE001
                elapsed = time.time() - started
                entry["errors"] += 1
                entry["runs"].append({"topic": topic, "seconds": round(elapsed, 1),
                                      "error": str(exc)[:300]})
                print(f"   error · {str(exc)[:120]}")
        runs = [r for r in entry["runs"] if "score" in r]
        entry["score"] = round(sum(r["score"] for r in runs) / len(runs), 1) if runs else 0
        entry["avg_seconds"] = round(sum(r["seconds"] for r in entry["runs"]) / len(entry["runs"]), 1)
        results.append(entry)

    results.sort(key=lambda e: (-e["score"], e.get("avg_seconds", 999)))
    print("\n" + "=" * 62)
    print(f"{'model':<30} {'score':>6} {'avg s':>7} {'errors':>7}")
    print("-" * 62)
    for entry in results:
        print(f"{entry['model']:<30} {entry['score']:>6.1f} {entry.get('avg_seconds', 0):>7.1f} {entry['errors']:>7}")

    payload = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "results": results}
    out_path = out_path or (ROOT / "var" / "bench" / "llm_models.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2))

    winner = results[0] if results and results[0]["score"] > 0 else None
    if winner:
        print(f"\nBest: {winner['model']} ({winner['score']}/100)")
        if apply_best:
            save_settings({"backends": {"llm_model": winner["model"],
                                        "llm_model_fast": winner["model"]}})
            print(f"Applied to var/settings.yaml (backends.llm_model={winner['model']})")

    # Keep the strongest raw output for human review.
    if winner:
        best_run = max((r for r in winner["runs"] if "data" in r), key=lambda r: r["score"])
        review = ROOT / "var" / "bench" / "llm_best_script.json"
        review.write_text(json.dumps(best_run, indent=2))
        print(f"Review copy: {review.relative_to(ROOT)}")
    return payload
