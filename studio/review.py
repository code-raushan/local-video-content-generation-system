"""Optional AI review of the finished cut (video input, not frame guessing)."""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx

from . import llm


def enabled() -> bool:
    return llm.available() and os.getenv("STUDIO_REVIEW_DISABLED", "") not in ("1", "true")


def _compress(video: Path) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="studio-review-"))
    out = tmp / "review.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(video),
        "-vf", "scale=540:960", "-r", "24",
        "-c:v", "libx264", "-preset", "fast", "-crf", "28",
        "-an", "-movflags", "+faststart", str(out),
    ], capture_output=True, timeout=300, check=True)
    return out


def _extract_json(text: str) -> dict[str, Any] | None:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            return None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None


def review_cut(video: Path, storyboard: dict[str, Any], qc: dict[str, Any]) -> dict[str, Any]:
    cfg = llm.config()
    model = os.getenv("STUDIO_REVIEW_MODEL") or "glm-5.3-flash"
    if not (cfg["base_url"] and cfg["api_key"]):
        return {"skipped": "no LLM configured"}

    compressed = _compress(video)
    try:
        payload = base64.b64encode(compressed.read_bytes()).decode()
    finally:
        pass

    scenes = storyboard.get("scenes") or []
    transcript = "\n".join(
        f"{s['id']} [{float(s.get('start', 0)):.1f}s] {s.get('narration', '')}" for s in scenes
    )
    prompt = (
        "You are a blunt short-form video editor reviewing a finished Reel. "
        "Watch it and report only concrete, timestamped problems and the highest-impact fixes. "
        "Judge the hook (first 2 seconds), pacing, caption legibility/safe area, scene-to-scene "
        "continuity, visual quality, and whether the argument lands. "
        "Do not invent facts. Return JSON only: "
        '{"verdict":"ship"|"revise","summary":str,'
        '"issues":[{"at":"0:12","severity":"high|medium|low","issue":str,"fix":str}],'
        '"top_fixes":[str,str,str]}\n\n'
        f"QC metrics: {json.dumps(qc.get('metrics', {}), ensure_ascii=False)}\n"
        f"Transcript with scene times:\n{transcript}"
    )
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "video_url", "video_url": {"url": "data:video/mp4;base64," + payload}},
            ],
        }],
        "max_tokens": 1600,
        "temperature": 0.2,
    }
    try:
        response = httpx.post(
            f"{cfg['base_url']}/chat/completions",
            headers={
                "Authorization": f"Bearer {cfg['api_key']}",
                "x-opencode-session": cfg["session"],
                "Content-Type": "application/json",
            },
            json=body,
            timeout=300,
        )
    except Exception as exc:  # noqa: BLE001
        return {"model": model, "error": str(exc)[:400]}

    if response.status_code != 200:
        return {"model": model, "error": f"HTTP {response.status_code}: {response.text[:400]}"}

    content = (response.json()["choices"][0]["message"].get("content") or "").strip()
    parsed = _extract_json(content)
    return {
        "model": model,
        "verdict": (parsed or {}).get("verdict", "unknown"),
        "summary": (parsed or {}).get("summary", ""),
        "issues": (parsed or {}).get("issues", []),
        "top_fixes": (parsed or {}).get("top_fixes", []),
        "raw": content if not parsed else "",
    }
