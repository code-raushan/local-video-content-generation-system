"""Music, sound design and final audio mastering (numpy + ffmpeg)."""
from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Any

import numpy as np

from .util import check, run

SR = 48000

CHORDS = [
    [220.00, 261.63, 329.63],  # Am
    [174.61, 220.00, 261.63],  # F
    [261.63, 329.63, 392.00],  # C
    [196.00, 246.94, 293.66],  # G
]


def _env(n: int, attack: float, release: float, sr: int = SR) -> np.ndarray:
    a = max(1, int(attack * sr))
    r = max(1, int(release * sr))
    env = np.ones(n, dtype=np.float32)
    a = min(a, n)
    r = min(r, n)
    env[:a] = np.linspace(0, 1, a, dtype=np.float32) ** 1.5
    env[-r:] *= np.linspace(1, 0, r, dtype=np.float32) ** 1.5
    return env


def _reverb(signal: np.ndarray, decay: float = 1.6, mix: float = 0.28,
            sr: int = SR) -> np.ndarray:
    if signal.size == 0:
        return signal
    rng = np.random.default_rng(7)
    n = int(decay * sr)
    ir = rng.normal(0, 1, n).astype(np.float32) * np.exp(-np.linspace(0, 6, n)).astype(np.float32)
    ir[: int(0.01 * sr)] *= np.linspace(0, 1, int(0.01 * sr))
    # A dark, smooth tail: a raw noise IR puts broadband hiss under the voice.
    ir = np.convolve(ir, np.ones(32, dtype=np.float32) / 32, mode="same")
    ir /= np.sqrt(np.sum(ir ** 2)) or 1.0
    size = 1
    while size < signal.size + n:
        size <<= 1
    wet = np.fft.irfft(np.fft.rfft(signal, size) * np.fft.rfft(ir, size), size)[: signal.size]
    wet = wet.astype(np.float32)
    wet /= (np.max(np.abs(wet)) + 1e-6)
    return (1 - mix) * signal + mix * wet * (np.max(np.abs(signal)) + 1e-6)


def build_music(path: Path, duration: float, *, bpm: int = 96, mood: str = "cinematic",
                energy: float = 0.35) -> Path:
    n = int(duration * SR) + SR
    t = np.arange(n, dtype=np.float32) / SR
    music = np.zeros(n, dtype=np.float32)

    bar = 4.0
    idx = 0
    cursor = 0.0
    while cursor < duration:
        chord = CHORDS[idx % len(CHORDS)]
        length = min(bar, duration - cursor + 0.6)
        count = int(length * SR)
        if count <= 0:
            break
        seg = np.zeros(count, dtype=np.float32)
        for note_i, freq in enumerate(chord):
            for detune in (-0.0025, 0.0025):
                f = freq * (1 + detune)
                phase = np.random.default_rng(idx * 11 + note_i).uniform(0, 6.28)
                wave_ = np.sin(2 * np.pi * f * np.arange(count) / SR + phase)
                wave_ += 0.18 * np.sin(2 * np.pi * f * 2 * np.arange(count) / SR)
                seg += wave_.astype(np.float32) * (0.55 ** note_i)
        seg *= _env(count, 0.9, 1.2)
        # gentle low-pass: moving average
        kernel = np.ones(48, dtype=np.float32) / 48
        seg = np.convolve(seg, kernel, mode="same").astype(np.float32)
        start = int(cursor * SR)
        end = min(n, start + count)
        music[start:end] += seg[: end - start]
        cursor += bar
        idx += 1

    # sub pulse (heartbeat of the edit)
    beat = 60.0 / bpm
    pulse = np.zeros(n, dtype=np.float32)
    pos = 0.0
    while pos < duration:
        length = int(0.5 * SR)
        s = int(pos * SR)
        e = min(n, s + length)
        if e > s:
            env = np.exp(-np.linspace(0, 12, e - s)).astype(np.float32)
            tone = np.sin(2 * np.pi * 55 * np.arange(e - s) / SR).astype(np.float32)
            pulse[s:e] += tone * env * 0.5
        pos += beat * 2

    # Tonal bed only. The old filtered-white-noise "air" layer was audible as hiss.
    mono = music * 0.55 + pulse * 0.5 * energy
    mono = _reverb(mono, decay=2.2, mix=0.18)
    # Keep the score below the sibilance band so narration stays clean.
    mono = np.convolve(mono, np.ones(12, dtype=np.float32) / 12, mode="same").astype(np.float32)

    # stereo width via a tiny delay
    delay = int(0.012 * SR)
    left = mono
    right = np.concatenate([np.zeros(delay, dtype=np.float32), mono[:-delay]])
    stereo = np.stack([left, right], axis=1)[: n]

    fade = int(0.8 * SR)
    stereo[:fade] *= np.linspace(0, 1, fade)[:, None]
    stereo[-fade:] *= np.linspace(1, 0, fade)[:, None]
    peak = np.max(np.abs(stereo)) or 1.0
    stereo = stereo / peak * 0.32
    _write_wav(path, stereo)
    return path


def _write_wav(path: Path, stereo: np.ndarray, sr: int = SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.clip(stereo, -1, 1)
    pcm = (data * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(pcm.shape[1] if pcm.ndim > 1 else 1)
        out.setsampwidth(2)
        out.setframerate(sr)
        out.writeframes(pcm.tobytes())


def _whoosh(duration: float = 0.45) -> np.ndarray:
    n = int(duration * SR)
    rng = np.random.default_rng(11)
    noise = rng.normal(0, 1, n).astype(np.float32)
    sweep = np.linspace(0.02, 0.5, n, dtype=np.float32)
    out = np.zeros(n, dtype=np.float32)
    acc = 0.0
    for i in range(n):
        acc += sweep[i] * (noise[i] - acc)
        out[i] = acc
    fade = max(1, int(0.06 * SR))
    env = np.ones(n, dtype=np.float32)
    env[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
    env[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    out *= env
    return out / (np.max(np.abs(out)) + 1e-6)


def _impact(duration: float = 0.85) -> np.ndarray:
    n = int(duration * SR)
    t = np.arange(n) / SR
    low = np.sin(2 * np.pi * 52 * t) * np.exp(-t * 6.5)
    click = np.random.default_rng(5).normal(0, 1, n) * np.exp(-t * 60)
    out = (low * 0.9 + click * 0.22).astype(np.float32)
    release = max(1, int(0.35 * SR))
    env = np.ones(n, dtype=np.float32)
    env[-release:] *= np.linspace(1, 0, release, dtype=np.float32) ** 1.5
    out *= env
    return out / (np.max(np.abs(out)) + 1e-6)


def _riser(duration: float = 2.0) -> np.ndarray:
    n = int(duration * SR)
    t = np.arange(n) / SR
    env = (t / duration) ** 2
    tone = np.sin(2 * np.pi * (180 + 420 * (t / duration)) * t).astype(np.float32)
    noise = np.random.default_rng(13).normal(0, 1, n).astype(np.float32)
    noise = np.convolve(noise, np.ones(120, dtype=np.float32) / 120, mode="same").astype(np.float32)
    out = (tone * 0.35 + noise * 0.5) * env
    return out / (np.max(np.abs(out)) + 1e-6)


def _ambience(duration: float = 8.0) -> np.ndarray:
    """Tonal room tone. No broadband noise; this must never read as hiss."""
    n = int(duration * SR)
    t = np.arange(n, dtype=np.float32) / SR
    return (
        0.60 * np.sin(2 * np.pi * 48 * t)
        + 0.22 * np.sin(2 * np.pi * 96 * t)
    ).astype(np.float32) * 0.08


def build_sfx(path: Path, events: list[dict[str, Any]], duration: float) -> Path:
    n = int(duration * SR) + SR
    track = np.zeros(n, dtype=np.float32)
    for event in events:
        kind = event.get("kind", "whoosh")
        start = int(float(event.get("at", 0)) * SR)
        if kind == "ambience":
            clip = _ambience(min(float(event.get("duration", duration)), duration + 1.0))
        else:
            clip = {"whoosh": _whoosh, "impact": _impact, "riser": _riser}.get(kind, _whoosh)()
        gain = float(event.get("gain", 0.5))
        end = min(n, start + clip.size)
        if start >= n:
            continue
        track[start:end] += clip[: end - start] * gain
    stereo = np.stack([track, track], axis=1)[: n]
    peak = np.max(np.abs(stereo)) or 1.0
    stereo = stereo / peak * 0.5
    _write_wav(path, stereo)
    return path


def build_mix(narration: Path, music: Path, sfx: Path, out: Path) -> Path:
    """Ducked voice + music + sfx, normalised, ready for the renderer."""
    out.parent.mkdir(parents=True, exist_ok=True)
    filter_complex = (
        "[0:a]asplit=2[nar][sc];"
        "[1:a]volume=0.12[mus];"
        "[mus][sc]sidechaincompress=threshold=0.03:ratio=6:attack=8:release=320[duck];"
        "[duck][nar]amix=inputs=2:normalize=0[bed];"
        "[2:a]volume=0.55[fx];"
        "[bed][fx]amix=inputs=2:normalize=0,"
        "highpass=f=65,lowpass=f=16000,"
        "loudnorm=I=-16:TP=-1.5:LRA=9,alimiter=limit=0.97[aout]"
    )
    check([
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(narration), "-i", str(music), "-i", str(sfx),
        "-filter_complex", filter_complex,
        "-map", "[aout]",
        "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le",
        str(out),
    ], timeout=600)
    return out


def master(video: Path, out: Path, *, width: int = 1080, height: int = 1920,
           fps: int = 30, crf: int = 14) -> Path:
    """Remux the Remotion render. Re-encoding here is the biggest quality loss."""
    out.parent.mkdir(parents=True, exist_ok=True)
    result = run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(video),
        "-c", "copy", "-movflags", "+faststart", str(out),
    ], timeout=600)
    if result.returncode != 0 or not out.exists():
        check([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(video),
            "-c:v", "libx264", "-preset", "slow", "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-r", str(fps),
            "-s", f"{width}x{height}",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart",
            str(out),
        ], timeout=1200)
    return out
