"""Heuristic word timing. A forced aligner can replace this later."""
from __future__ import annotations

import re
from typing import Any


def _weights(words: list[str]) -> list[float]:
    out = []
    for word in words:
        w = max(0.6, len(re.sub(r"[^A-Za-z0-9']", "", word)) * 0.32 + 0.55)
        if re.search(r"[,;:]$", word):
            w += 0.18
        if re.search(r"[.!?]$", word):
            w += 0.42
        out.append(w)
    return out


def align_scene(words: list[str], start: float, end: float) -> list[dict[str, Any]]:
    duration = max(0.2, end - start)
    weights = _weights(words)
    total = sum(weights) or 1.0
    # Leave a little tail so captions do not sit on the silence between scenes.
    usable = duration * 0.97
    cursor = start
    out = []
    for word, weight in zip(words, weights):
        span = usable * weight / total
        out.append({"word": word, "start": round(cursor, 3), "end": round(cursor + span, 3)})
        cursor += span
    return out


def tokenize(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9'’\-]+[.,!?;:]?|[—–-]", text)


def align_all(scenes: list[dict[str, Any]], spans: list[tuple[float, float]]) -> list[list[dict[str, Any]]]:
    return [align_scene(tokenize(scene["narration"]), s, e) for scene, (s, e) in zip(scenes, spans)]
