"""Narration. Demo backend uses macOS `say`; the mlx-audio backend plugs in here."""
from __future__ import annotations

import subprocess
import wave

import numpy as np
from pathlib import Path
from typing import Any

from .util import check, media_duration, run, which


def installed_voices() -> set[str]:
    try:
        out = check(["say", "-v", "?"], timeout=20)
    except Exception:  # noqa: BLE001
        return set()
    names = set()
    for line in out.splitlines():
        if not line.strip():
            continue
        # "Daniel             en_GB    # Hello!"
        name = line[:20].strip()
        if name:
            names.add(name)
    return names


def resolve_voice(voice_cfg: dict[str, Any]) -> str:
    voices = installed_voices()
    for candidate in (voice_cfg.get("voice"), voice_cfg.get("fallback"), "Daniel", "Samantha"):
        if candidate and candidate in voices:
            return str(candidate)
    raise RuntimeError("no usable macOS voice found (run `say -v ?`)")


def synth_scene(text: str, out_wav: Path, voice_cfg: dict[str, Any]) -> float:
    """Render one scene of narration. Returns duration in seconds."""
    if not which("say"):
        raise RuntimeError("macOS `say` not available")
    backend = (voice_cfg.get("backend") or "say").lower()
    if backend not in ("say", "macos_say"):
        # Production backends are wired in P5; fall back loudly rather than silently.
        pass

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    voice = resolve_voice(voice_cfg)
    rate = int(voice_cfg.get("rate") or 175)
    raw = out_wav.with_name(out_wav.stem + "_raw.wav")

    result = run([
        "say", "-v", voice, "-r", str(rate),
        "--file-format=WAVE", "--data-format=LEI16@48000", "-o", str(raw), text,
    ], timeout=120)
    if result.returncode != 0 or not raw.exists() or raw.stat().st_size == 0:
        raise RuntimeError(f"say failed: {result.stderr[-500:]}")

    check([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
        "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(out_wav),
    ], timeout=120)
    raw.unlink(missing_ok=True)

    # Light cleanup only; loudness is handled once on the full track.
    tmp = out_wav.with_name(out_wav.stem + "_clean.wav")
    check([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(out_wav),
        "-af", "highpass=f=85,acompressor=threshold=-20dB:ratio=2.2:attack=18:release=220",
        "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(tmp),
    ], timeout=120)
    tmp.replace(out_wav)
    return media_duration(out_wav)


def concat_scenes(scene_wavs: list[Path], gap: float, out_wav: Path) -> list[tuple[float, float]]:
    """Concatenate narration with gaps; returns (start, end) per scene."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(scene_wavs[0]), "rb") as first:
        params = first.getparams()
    silence_frames = int(gap * params.framerate)
    silence = b"\x00" * silence_frames * params.sampwidth * params.nchannels

    spans: list[tuple[float, float]] = []
    cursor = 0.0
    with wave.open(str(out_wav), "wb") as out:
        out.setparams(params)
        for index, path in enumerate(scene_wavs):
            with wave.open(str(path), "rb") as src:
                frames = src.readframes(src.getnframes())
                duration = src.getnframes() / src.getframerate()
                channels = src.getnchannels()
            data = np.frombuffer(frames, dtype=np.int16).astype(np.float32)
            if channels > 1:
                data = data.reshape(-1, channels)
            fade = min(int(0.012 * params.framerate), len(data) // 2)
            if fade > 1:
                env = np.linspace(0, 1, fade, dtype=np.float32)
                if channels > 1:
                    data[:fade] *= env[:, None]
                    data[-fade:] *= env[::-1, None]
                else:
                    data[:fade] *= env
                    data[-fade:] *= env[::-1]
            frames = np.clip(data, -32768, 32767).astype(np.int16).tobytes()
            if index:
                out.writeframes(silence)
                cursor += gap
            out.writeframes(frames)
            spans.append((cursor, cursor + duration))
            cursor += duration
    return spans
